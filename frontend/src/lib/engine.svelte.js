// Practice loop: reference audio, the five modes, scoring, chapter navigation.
import { api, getJson, postWav, sleep, Aborted } from "./api.js";
import { mic, Take, encodeWav, rmsOf } from "./mic.js";
import { Follower, DEFAULTS as FOLLOW } from "./follower.js";
import { flatten, trusted, wordAtFraction } from "./text.js";
import { AppError } from "./i18n.svelte.js";
import {
  app,
  chapter,
  results,
  settings,
  saveSettings,
  say,
  sayError,
  savePosition,
  newSessionId,
} from "./store.svelte.js";

export const audio = new Audio();
audio.preload = "auto";
audio.addEventListener("play", () => (app.paused = false));
audio.addEventListener(
  "pause",
  () => (app.paused = !audio.ended && audio.currentTime > 0),
);

let run = null; // AbortController of the running loop
let follow = null; // controls of the follow loop while it runs
const audioCache = new Map();

function refParams() {
  return `engine=${encodeURIComponent(settings.engine)}&voice=${encodeURIComponent(settings.voice)}&clone=${settings.clone ? 1 : 0}`;
}
const loc = (i) => {
  const f = chapter.flat[i];
  if (!f) throw new RangeError(`No sentence ${i} in this chapter`);
  return `${app.book.id}/${app.ch}/${f.p}/${f.s}`;
};
export function getAudio(i) {
  const u = `/api/tts/${loc(i)}?${refParams()}`;
  if (!audioCache.has(u)) {
    audioCache.set(
      u,
      api(u)
        .then((r) => r.blob())
        .then((b) => URL.createObjectURL(b))
        .catch((e) => {
          audioCache.delete(u);
          throw e;
        }),
    );
  }
  return audioCache.get(u);
}
export const clearAudioCache = () => audioCache.clear();

function prefetch(i, count = 2) {
  // One at a time, so the next sentence never waits behind the one after it.
  let p = Promise.resolve();
  for (let k = 1; k <= count && i + k < chapter.flat.length; k++)
    p = p.then(() => getAudio(i + k)).catch(() => {});
}

/**
 * With `karaoke` (a sentence index), the guide follows the audio word by word.
 * Always 1x: stretched speech sounds wrong and blurs the linking.
 */
export function playUrl(url, sig, { karaoke = -1 } = {}) {
  return new Promise((resolve, reject) => {
    audio.src = url;
    audio.playbackRate = 1;
    let raf = 0;
    // Runs once per frame until cleanup(): ended, error or abort.
    const tick = () => {
      if (karaoke >= 0 && audio.duration) {
        const w = chapter.flat[karaoke].weights;
        // Kokoro leaves ~0.2 s of silence at each end.
        const pad = Math.min(0.25, audio.duration * 0.08);
        const frac =
          (audio.currentTime - pad) / Math.max(0.1, audio.duration - 2 * pad);
        const you = wordAtFraction(w, Math.max(0, frac));
        app.live = {
          ...app.live,
          i: karaoke,
          you,
          guide: Math.min(w.length, you + 1),
          state: "listening",
        };
      }
      raf = requestAnimationFrame(tick);
    };
    const cleanup = () => {
      audio.onended = audio.onerror = null;
      cancelAnimationFrame(raf);
    };
    audio.onended = () => {
      cleanup();
      if (karaoke >= 0)
        app.live = {
          ...app.live,
          you: chapter.flat[karaoke].tokens.length,
          guide: 0,
        };
      resolve();
    };
    audio.onerror = () => {
      cleanup();
      reject(new AppError("errors.playback"));
    };
    sig?.addEventListener(
      "abort",
      () => {
        cleanup();
        audio.pause();
        reject(new Aborted());
      },
      { once: true },
    );
    if (karaoke >= 0) raf = requestAnimationFrame(tick);
    audio.play().catch((e) => {
      cleanup();
      reject(e);
    });
  });
}

async function playSentence(i, sig) {
  const slow = setTimeout(() => say("msg.generating"), 400);
  let url;
  try {
    url = await getAudio(i);
  } finally {
    clearTimeout(slow);
  }
  if (sig?.aborted) throw new Aborted();
  say(settings.mode === "shadow" ? "msg.readAlong" : "msg.listening");
  return playUrl(url, sig, { karaoke: i });
}

async function score(i, wav, mode, show = true) {
  const res = await postWav(
    `/api/score/${loc(i)}?${refParams()}&session=${app.session}&mode=${mode}`,
    wav,
  );
  if (show) showResult(i, res);
  return res;
}

export function showResult(i, res) {
  results.set(i, res);
  if (settings.mode !== "follow") {
    if (trusted(res)) say("msg.score", { n: Math.round(res.score) });
    else say(`take.${res.quality.issue}`);
    if (app.live.i === i)
      app.live = {
        ...app.live,
        you: chapter.flat[i].tokens.length,
        guide: 0,
        state: "idle",
      };
  }
  app.latest = i;
  if (trusted(res)) app.sessionScores = [...app.sessionScores, res.score];
}

const estSeconds = (i) => Math.max(2, chapter.flat[i].tokens.length * 0.45);

/** Has the reader got to the end of sentence i? Asked by the recorder at each pause. */
async function readToEnd(i, wav) {
  const timeout = new AbortController();
  const t = setTimeout(() => timeout.abort(), 1500);
  try {
    const r = await postWav(
      `/api/locate/${loc(i)}?${refParams()}`,
      wav,
      timeout.signal,
    );
    return r.fraction >= 0.85;
  } finally {
    clearTimeout(t);
  }
}
const onLevel = (v) => (app.level = v);

async function recordStep(sig, opts) {
  await mic.init();
  app.canFinish = true;
  try {
    return await mic.record(sig, { onLevel, ...opts });
  } finally {
    app.canFinish = false;
  }
}

async function step(i, sig, mode) {
  app.live = { ...app.live, i, you: 0, guide: 0, state: "idle" };
  if (mode === "listen") return playSentence(i, sig);
  if (mode === "repeat") return repeatStep(i, sig);
  if (mode === "shadow") return shadowStep(i, sig);
  if (mode === "readfirst") return readFirstStep(i, sig);
}

/** Listen, read it from the Kindle, and again until the grade is reached. */
async function repeatStep(i, sig) {
  // Unbounded on purpose: the turn has no time limit and repeats until the reader passes.
  for (let attempt = 1; ; attempt++) {
    app.live = { ...app.live, you: 0, guide: 0, state: "idle" };
    await playSentence(i, sig);
    await sleep(250, sig); // let the speaker tail die out before the mic opens
    say(attempt === 1 ? "msg.yourTurn" : "msg.attempt", { n: attempt }, "rec");
    app.live = {
      ...app.live,
      you: 0,
      guide: chapter.flat[i].tokens.length,
      state: "turn",
    };
    const wav = await recordStep(sig, {
      startTimeout: Infinity,
      minVoiced: 0.3,
      preRoll: 0.5,
      maxSec: estSeconds(i) * 3 + 5,
      silenceSec: 0.7,
      hardSilence: 2.5,
      confirmEnd: (w) => readToEnd(i, w),
    });
    say("msg.comparing");
    const res = await score(i, wav, "repeat");
    if (!trusted(res)) {
      app.retry = null; // showResult already asked for a better take; it is no failed attempt
      await sleep(3500, sig);
      continue;
    }
    const got = Math.round(res.score);
    if (got >= settings.passScore) {
      app.retry = null;
      say("msg.passed", { n: got });
      return res;
    }
    app.retry = { i, got };
    say("msg.needMore", { n: got, need: settings.passScore });
    await sleep(2200, sig);
  }
}

async function shadowStep(i, sig) {
  await mic.init();
  const played = playSentence(i, sig);
  played.catch(() => {});
  say("msg.readAlong", {}, "rec");
  const wav = await recordStep(sig, {
    hold: played,
    silenceSec: 0.8,
    maxSec: estSeconds(i) * 3 + 6,
  });
  await played.catch(() => {});
  say("msg.comparing");
  return score(i, wav, "shadow");
}

async function readFirstStep(i, sig) {
  getAudio(i).catch(() => {});
  say("msg.readFirst", {}, "rec");
  app.live = {
    ...app.live,
    you: 0,
    guide: chapter.flat[i].tokens.length,
    state: "turn",
  };
  const wav = await recordStep(sig, { maxSec: estSeconds(i) * 3 + 6 });
  const scored = score(i, wav, "readfirst", false);
  await playSentence(i, sig);
  const res = await scored;
  showResult(i, res);
  return res;
}

export async function runFrom(i, { once = false, mode = settings.mode } = {}) {
  // One pass per chapter; each continuing pass moves to the next chapter, so
  // the chapter count bounds the loop.
  const chapters = app.book?.chapters.length ?? 0;
  let start = i;
  let firstOnly = once;
  for (let pass = 0; pass <= chapters; pass++) {
    const next = await runChapter(start, firstOnly, mode);
    if (!next) return;
    start = 0;
    firstOnly = false;
  }
}

/** Resolves true when it opened the next chapter and the run goes on there. */
async function runChapter(i, once, mode) {
  stopRun();
  app.retry = null;
  const ctrl = new AbortController();
  run = ctrl;
  app.running = true;
  const sig = ctrl.signal;
  try {
    if (mode === "follow") return await followChapter(i, sig);
    return await stepChapter(i, sig, once, mode);
  } catch (e) {
    if (e.name !== "AbortError") sayError(e);
    return false;
  } finally {
    if (run === ctrl) {
      run = null;
      app.running = false;
      app.canFinish = false;
      app.level = 0;
    }
  }
}

async function followChapter(i, sig) {
  const why = await followFrom(i, sig);
  if (why !== "chapter-end" || sig.aborted) return false;
  if (app.ch + 1 >= app.book.chapters.length) {
    say("msg.bookEnd");
    return false;
  }
  await openNextChapter();
  setTimeout(() => app.message.key === "msg.sectionTitle" && say(""), 3500);
  return true;
}

async function stepChapter(i, sig, once, mode) {
  let reachedEnd = false;
  for (let k = i; k < chapter.flat.length; k++) {
    setCursor(k);
    prefetch(k);
    await step(k, sig, mode);
    if (sig.aborted) return false;
    if (once || !settings.auto) {
      if (!once && k + 1 < chapter.flat.length) setCursor(k + 1);
      break;
    }
    if (mode !== "listen") await sleep(900, sig);
    if (k === chapter.flat.length - 1) reachedEnd = true;
  }
  if (!sig.aborted) say(reachedEnd ? "msg.sectionEnd" : "msg.ready");
  if (
    reachedEnd &&
    settings.auto &&
    !once &&
    app.ch + 1 < app.book.chapters.length
  ) {
    await openNextChapter();
    return true;
  }
  return false;
}

async function openNextChapter() {
  run = null;
  await openChapter(app.ch + 1, 0);
  say("msg.sectionTitle", { n: app.ch + 1, title: app.book.chapters[app.ch].title });
}

export function stopRun() {
  if (run) {
    run.abort();
    run = null;
  }
  audio.pause();
  app.running = false;
  app.canFinish = false;
  app.level = 0;
}

export function togglePlay() {
  if (!app.book) return;
  if (
    app.running &&
    settings.mode === "listen" &&
    audio.currentTime > 0 &&
    !audio.ended
  ) {
    if (audio.paused) audio.play();
    else audio.pause();
    return;
  }
  if (app.running) {
    stopRun();
    say("msg.paused");
    return;
  }
  runFrom(app.idx);
}

/** Space: end the recording, or in follow mode "I finished this sentence". */
export function finishNow() {
  if (follow) follow.finish();
  else if (mic.stop) mic.stop();
  else togglePlay();
}

export function move(delta) {
  if (follow) return follow.jump(app.idx + delta);
  const wasRunning = app.running;
  stopRun();
  setCursor(app.idx + delta);
  if (wasRunning) runFrom(app.idx);
}

export function jumpTo(i) {
  if (follow) return follow.jump(i);
  runFrom(i);
}

// Follow mode keeps the mic open. At each pause, and every CHECK_EVERY s of reading,
// /api/locate aligns the take with the reference: it says whether and where the sentence ended.

const CHECK_EVERY = 2.5; // seconds of reading between position checks

async function followFrom(i0, sig) {
  await mic.init();
  const sr = mic.sampleRate;
  const f = new Follower({
    secPerUnit: settings.followSpu ?? FOLLOW.secPerUnit,
    lead: settings.lead,
  });
  const quiet = () => Math.max(FOLLOW.minThreshold, (f.floor ?? 0) * 3.5);
  let i = i0;
  let take = new Take();
  let checking = 0; // when the pending check began (ms)
  let serverDown = false,
    lastCheck = 0,
    gen = 0;
  // The sentence is over, but the scorer needs silence after the last word: the
  // cut waits for TRAIL seconds of it, or for the next sentence to start.
  let pending = false;
  // Most of it read and the reader stopped: a long enough silence ends it.
  // (The alignment can read 0.7-0.9 at the true end of a hesitant reading.)
  let soft = false;
  const TRAIL = 0.8,
    SOFT_SILENCE = 1.5,
    SOFT_FRAC = 0.6,
    SLOW_CHECK = 1500;

  const begin = (k, carry = new Take()) => {
    i = k;
    gen++;
    setCursor(i);
    take = carry;
    lastCheck = 0;
    pending = soft = false;
    checking = 0;
    f.reset(chapter.flat[i].weights, voicedSeconds(carry, sr, quiet()));
    getAudio(i).catch(() => {});
    prefetch(i, 2);
    publish(f.snapshot());
    guide.start(i, f);
  };
  const publish = (snap) => {
    app.live = {
      i,
      you: snap.you,
      guide: snap.guide,
      state: snap.state,
      pace: snap.pace,
    };
  };

  /** End the sentence at sample `at` of `take`. snap: `at` is only approximate (from the alignment). */
  const cut = (at, snap = false) => {
    const done = i;
    if (snap) at = snapToPause(take.slice(), at, sr, quiet());
    const wav = encodeWav([take.slice(0, at)], sr);
    const rest = new Take([take.slice(at)]);
    settings.followSpu = f.secPerUnit;
    saveSettings();
    if (at > sr * 0.4) {
      score(done, wav, "follow").catch((e) => {
        if (e.status !== 422) sayError(e);
      });
    }
    if (done + 1 >= chapter.flat.length) return end("", "chapter-end");
    begin(done + 1, rest);
  };

  const check = async (isPause) => {
    checking = performance.now();
    const myGen = gen;
    const n = take.length;
    lastCheck = n / sr;
    const spokeAt = f.voiced; // to tell whether they spoke again while we waited
    try {
      const r = await postWav(
        `/api/locate/${loc(i)}?${refParams()}`,
        encodeWav([take.slice(0, n)], sr),
      );
      serverDown = false;
      if (myGen !== gen || sig.aborted || pending) return;
      const endAt = r.end == null ? null : Math.round(r.end * sr);
      const resumed = f.voiced > spokeAt + 0.05;
      // Past the end and well into the next sentence: cut there. (At the very
      // end the alignment reads 1.0-1.08; well into the next one, 1.15+.)
      if (endAt != null && r.fraction >= 1.12 && n - endAt > 1.0 * sr)
        cut(endAt, true);
      else if (isPause && r.fraction >= 0.9) {
        // The answer may come after they started the next sentence: then cut
        // where we asked, which was inside the pause.
        if (resumed) cut(n);
        else {
          pending = true;
          f.sync(1);
          publish(f.snapshot());
        }
      } else {
        f.sync(Math.min(1, r.fraction));
        soft = isPause && !resumed && r.fraction >= SOFT_FRAC;
        publish(f.snapshot());
      }
    } catch (e) {
      if (!(e instanceof Aborted)) serverDown = true;
    } finally {
      if (myGen === gen) checking = 0;
    }
  };

  let finishResolve;
  const finished = new Promise((res) => (finishResolve = res));
  const end = (msg, why = "") => {
    mic.listeners.delete(onChunk);
    guide.stop();
    follow = null;
    app.level = 0;
    app.live = { ...app.live, state: "idle" };
    if (msg) say(msg);
    finishResolve(why);
  };

  const onChunk = (c) => {
    if (sig.aborted) return;
    take.push(c);
    const snap = f.push(rmsOf(c), c.length, sr);
    app.level = Math.min(1, snap.level * 6);
    publish(snap);
    guide.update(snap);
    if (pending) {
      if (snap.voiced) return cut(take.length - c.length); // the next sentence began
      if (f.silence >= TRAIL) return cut(take.length);
      return;
    }
    if (snap.voiced) soft = false;
    else if (soft && f.silence >= SOFT_SILENCE) return cut(take.length);
    // No answer from the server (down, or still making the reference): go by loudness.
    const slow = checking && performance.now() - checking > SLOW_CHECK;
    if ((serverDown || slow) && snap.fallbackEnd) {
      pending = true;
      return;
    }
    if (checking) return;
    const readFor = take.length / sr - lastCheck;
    if (snap.pause || (snap.state === "reading" && readFor > CHECK_EVERY))
      check(snap.pause);
  };

  follow = {
    finish: () => cut(take.length),
    jump: (k) => begin(Math.max(0, Math.min(chapter.flat.length - 1, k))),
  };
  sig.addEventListener("abort", () => end(""), { once: true });
  mic.listeners.add(onChunk);
  begin(i0);
  say("");
  return finished;
}

/**
 * Speech in a take that already belongs to the new sentence, measured in the
 * same 2048-sample windows the follower uses.
 */
function voicedSeconds(take, sr, thr) {
  const x = take.slice();
  let v = 0;
  for (let k = 0; k + 2048 <= x.length; k += 2048)
    if (rmsOf(x.subarray(k, k + 2048)) > thr) v += 2048 / sr;
  return v;
}

/**
 * The alignment's sentence end can be a few tenths off and clip a word. Move
 * the cut to the middle of the nearest real pause within 0.7 s, if there is one.
 */
function snapToPause(x, at, sr, thr) {
  const hop = Math.round(sr / 100); // 10 ms
  const from = Math.max(0, at - Math.round(0.7 * sr)),
    to = Math.min(x.length, at + Math.round(0.7 * sr));
  let best = null,
    runStart = -1;
  const consider = (a, b) => {
    if (b - a < 0.12 * sr) return;
    const mid = (a + b) >> 1;
    const score = (b - a) / sr - (Math.abs(mid - at) / sr) * 0.8;
    // A soft last sound ("-man") reads as quiet: cut well after the pause starts.
    const cutAt = Math.min(
      b - Math.round(0.05 * sr),
      Math.max(mid, a + Math.round(0.35 * sr)),
    );
    if (!best || score > best.score) best = { mid: cutAt, score };
  };
  for (let k = from; k + hop <= to; k += hop) {
    const quiet = rmsOf(x.subarray(k, k + hop)) < thr;
    if (quiet && runStart < 0) runStart = k;
    if (!quiet && runStart >= 0) {
      consider(runStart, k);
      runStart = -1;
    }
  }
  if (runStart >= 0) consider(runStart, to);
  return best ? best.mid : Math.min(x.length, at + Math.round(0.25 * sr));
}

// Optional reference voice in follow mode (with headphones): it plays at its
// natural speed and holds back when it gets too far ahead of the reader.
const guide = {
  i: -1,
  async start(i, f) {
    this.stop();
    this.i = i;
    if (!settings.guideVoice) return;
    try {
      const url = await getAudio(i);
      if (this.i !== i) return;
      audio.src = url;
      audio.playbackRate = 1;
      if (this.i === i) audio.play().catch(() => {});
    } catch {}
  },
  update(snap) {
    if (!settings.guideVoice || !audio.src || !audio.duration) return;
    const ahead = audio.currentTime / audio.duration - snap.fraction;
    if (!audio.paused && snap.state === "waiting" && ahead > 0.25)
      audio.pause();
    else if (
      audio.paused &&
      !audio.ended &&
      snap.state === "reading" &&
      audio.currentTime > 0
    )
      audio.play().catch(() => {});
  },
  stop() {
    this.i = -1;
    audio.pause();
  },
};

export function setCursor(i) {
  const n = chapter.flat.length;
  if (!n) return;
  app.idx = Math.max(0, Math.min(i, n - 1));
  savePosition();
}

export async function openBook(id) {
  stopRun();
  app.book = await getJson(`/api/books/${id}`);
  app.view = "reader";
  localStorage.setItem("ph-last-book", id);
  app.sessionScores = [];
  app.session = newSessionId();
  const pos = JSON.parse(localStorage.getItem(`ph-pos-${id}`) || "{}");
  await openChapter(
    Math.min(pos.ch || 0, app.book.chapters.length - 1),
    pos.idx || 0,
  );
}

export async function openChapter(k, startIdx = 0) {
  stopRun();
  app.ch = k;
  chapter.flat = flatten(app.book.chapters[k]);
  results.clear();
  app.latest = null;
  app.live = { i: -1, you: 0, guide: 0, state: "idle", pace: app.live.pace };
  setCursor(startIdx);
  say("");
}

export function leaveBook() {
  stopRun();
  app.view = "library";
}

export function newSession() {
  app.session = newSessionId();
  app.sessionScores = [];
  results.clear();
  app.latest = null;
}

export async function loadLibrary() {
  app.books = await getJson("/api/books");
}

/** Upload an EPUB and refresh the library; returns the book's summary. */
export async function uploadBook(file) {
  const fd = new FormData();
  fd.append("file", file);
  const book = await getJson("/api/books", { method: "POST", body: fd });
  await loadLibrary();
  return book;
}
