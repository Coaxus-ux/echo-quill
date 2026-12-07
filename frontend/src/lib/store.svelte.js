import { DEFAULTS as FOLLOW } from "./follower.js";

// App state shared by the components. Settings persist in localStorage
// (ph-settings, ph-pos-<book>, ph-last-book).

const DEFAULT_SETTINGS = {
  engine: "kokoro", voice: "af_heart", mode: "repeat", clone: false, auto: true,
  enrolLang: null, lead: 2, guideVoice: false, followSpu: null, passScore: 80, v: 2,
}; // enrolLang null: the voice passage follows the UI language

function loadSettings() {
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem("ph-settings") || "{}"); } catch {}
  // v2: reading from the Kindle is listen → read → repeat below the grade; the
  // continuous mode stays as an option. Playback speed is gone (always 1x).
  if ((saved.v ?? 1) < 2) { if (saved.mode === "follow") saved.mode = "repeat"; saved.v = 2; }
  delete saved.rate;
  return { ...DEFAULT_SETTINGS, ...saved };
}

export const settings = $state(loadSettings());
export const saveSettings = () => localStorage.setItem("ph-settings", JSON.stringify(settings));

// Labels and descriptions live in the locales (modes.<id>.label / .desc).
export const MODES = ["repeat", "follow", "listen", "shadow", "readfirst"];
if (!MODES.includes(settings.mode)) settings.mode = "repeat";

export const newSessionId = () => new Date().toISOString().replace(/[^0-9]/g, "").slice(0, 14);

export const app = $state({
  status: null, // /api/status
  books: [],
  view: "library", // library | reader
  book: null,
  ch: 0,
  idx: 0, // current sentence in the chapter
  running: false,
  paused: false, // reference audio paused (listen mode)
  message: { key: "", params: {}, text: "", kind: "" }, // see say()
  level: 0, // microphone 0..1
  canFinish: false, // a recording is open and the reader can end it
  // Where the reader is in the current sentence (word indices) and what the guide is doing.
  live: { i: -1, you: 0, guide: 0, state: "idle", pace: settings.followSpu ? FOLLOW.secPerUnit / settings.followSpu : 1 },
  latest: null, // sentence index of the last result
  detail: null, // sentence index open in the detail drawer
  session: newSessionId(),
  sessionScores: [],
  dialog: null, // voice | report | settings
  guide: false, // the getting-started walkthrough is open
  retry: null, // { i, got }: the last try at sentence i scored below the grade
});

/** The chapter's sentences; large and replaced whole, never mutated in place. */
class Chapter {
  flat = $state.raw([]);
}
export const chapter = new Chapter();

/** Score results of this chapter by sentence index (with spectrograms: kept raw). */
class Results {
  byIdx = $state.raw({});
  set(i, res) { this.byIdx = { ...this.byIdx, [i]: res }; }
  clear() { this.byIdx = {}; }
}
export const results = new Results();

/**
 * The reader's status line, as a translation key (so it follows a language
 * change); `say("")` clears it.
 */
export function say(key, params = {}, kind = "") {
  app.message = { key, params, text: "", kind };
}

/** An error on the status line: translated when it carries a key, else its text. */
export function sayError(e) {
  app.message = { key: e.key ?? "", params: e.params ?? {}, text: e.key ? "" : e.message, kind: "err" };
}

export function savePosition() {
  if (app.book) localStorage.setItem(`ph-pos-${app.book.id}`, JSON.stringify({ ch: app.ch, idx: app.idx }));
}
