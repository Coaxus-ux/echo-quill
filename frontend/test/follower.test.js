// Replays real takes from data/recordings back to back, as if read in one go,
// and checks the follower cuts near the true sentence boundaries.
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { Follower, weightsOf } from "../src/lib/follower.js";

const ROOT = path.resolve(import.meta.dirname, "../..");
const REC = path.join(ROOT, "data/recordings");
const BOOKS = path.join(ROOT, "data/books");

function readWav(file) {
  const b = fs.readFileSync(file);
  let o = 12, sr = 16000, data = null, bits = 16, ch = 1;
  while (o < b.length - 8) {
    const id = b.toString("ascii", o, o + 4), size = b.readUInt32LE(o + 4);
    if (id === "fmt ") { ch = b.readUInt16LE(o + 10); sr = b.readUInt32LE(o + 12); bits = b.readUInt16LE(o + 22); }
    if (id === "data") { data = b.subarray(o + 8, o + 8 + size); break; }
    o += 8 + size + (size & 1);
  }
  assert.equal(bits, 16);
  const n = data.length / 2 / ch;
  const x = new Float32Array(n);
  for (let i = 0; i < n; i++) x[i] = data.readInt16LE(i * 2 * ch) / 32768;
  return { x, sr };
}

/** Linear resample: takes come at the mic's rate (48 kHz, 24 kHz, ...). */
function resample(x, from, to) {
  if (from === to) return x;
  const n = Math.floor((x.length * to) / from), y = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const t = (i * from) / to, k = Math.floor(t), f = t - k;
    y[i] = x[k] * (1 - f) + (x[Math.min(k + 1, x.length - 1)] ?? 0) * f;
  }
  return y;
}

/** Shorten leading/trailing silence to `keep` seconds, like a fluent reader's pause. */
function trim(x, sr, keep) {
  const hop = 512, e = [];
  for (let i = 0; i + hop <= x.length; i += hop) {
    let s = 0;
    for (let j = 0; j < hop; j++) s += x[i + j] ** 2;
    e.push(Math.sqrt(s / hop));
  }
  const thr = Math.max(0.012, [...e].sort((a, b) => a - b)[Math.floor(e.length * 0.1)] * 4);
  const first = e.findIndex((v) => v > thr), last = e.length - 1 - [...e].reverse().findIndex((v) => v > thr);
  const a = Math.max(0, first * hop - keep * sr), b = Math.min(x.length, (last + 1) * hop + keep * sr);
  return x.subarray(a, b);
}

// Whole-sentence takes only: cuts made by follow mode itself would test the test.
function followCuts() {
  const out = new Set();
  const dir = path.join(ROOT, "data/sessions");
  for (const f of fs.existsSync(dir) ? fs.readdirSync(dir) : []) {
    for (const line of fs.readFileSync(path.join(dir, f), "utf8").split("\n")) {
      if (line.includes('"mode": "follow"')) out.add(JSON.parse(line).recording);
    }
  }
  return out;
}

function takes() {
  const latest = new Map();
  const skip = followCuts();
  for (const f of fs.readdirSync(REC)) {
    if (skip.has(f)) continue;
    const m = f.match(/^(\w+)_(\d+)_(\d+)_(\d+)_(\d+)\.wav$/);
    if (!m) continue;
    const key = `${m[1]}_${m[2]}_${m[3]}_${m[4]}`;
    if (!latest.has(key) || latest.get(key).t < +m[5]) latest.set(key, { f, t: +m[5], loc: m.slice(1, 5) });
  }
  return [...latest.values()];
}

function run(sentences, gap) {
  const sr = 48000;
  const parts = sentences.map((s) => {
    const w = readWav(path.join(REC, s.f));
    return trim(resample(w.x, w.sr, sr), sr, gap / 2);
  });
  const bounds = [];
  let total = 0;
  for (const p of parts) bounds.push((total += p.length));
  const all = new Float32Array(total);
  let o = 0;
  for (const p of parts) { all.set(p, o); o += p.length; }

  // Ends come from the server in the app; here the true boundary stands in for
  // it, so the test checks what the follower owns: the guide and pause events.
  const f = new Follower();
  let i = 0;
  f.reset(weightsOf(sentences[0].text.split(/\s+/)));
  const pauses = [], missed = [];
  let maxLeadOver = 0, movedInSilence = 0, lastYou = 0, lastVoiced = true;
  for (let k = 0; k + 2048 <= all.length && i < sentences.length; k += 2048) {
    const c = all.subarray(k, k + 2048);
    let e = 0;
    for (const v of c) e += v * v;
    const snap = f.push(Math.sqrt(e / c.length), c.length, sr);
    maxLeadOver = Math.max(maxLeadOver, snap.guide - snap.you - f.o.lead);
    if (!snap.voiced && !lastVoiced && snap.you !== lastYou) movedInSilence++;
    lastYou = snap.you;
    lastVoiced = snap.voiced;
    const voiceEnd = bounds[i] - (gap / 2) * sr;
    if (snap.pause) {
      pauses.push(f.pauseSample);
      // Stand-in for the server: it says "done" when the pause is at the true end.
      if (Math.abs(f.pauseSample - voiceEnd) < 0.7 * sr) {
        f.sync(1);
        i++;
        if (i < sentences.length) f.reset(weightsOf(sentences[i].text.split(/\s+/)));
        lastYou = f.snapshot().you;
        continue;
      }
    }
    if (k > voiceEnd + gap * sr + 0.3 * sr) { // the break went by unchecked
      missed.push(i);
      i++;
      if (i < sentences.length) f.reset(weightsOf(sentences[i].text.split(/\s+/)));
      lastYou = f.snapshot().you;
    }
  }
  return { pauses, bounds, missed, maxLeadOver, movedInSilence, pace: f.secPerUnit, sr };
}

const book = JSON.parse(fs.readFileSync(path.join(BOOKS, "7cb269c46416.json"), "utf8"));
const para = (ch, p) => takes()
  .filter((t) => t.loc[0] === "7cb269c46416" && +t.loc[1] === ch && +t.loc[2] === p)
  .sort((a, b) => +a.loc[3] - +b.loc[3])
  .map((t) => ({ ...t, text: book.chapters[ch].paragraphs[p].sentences[+t.loc[3]] }));

// Shorter breaks may raise no pause; the engine also checks every few seconds while you read.
for (const gap of [1.2, 0.9]) {
  test(`real takes read in one go with ${gap}s pauses: guide and pause events`, () => {
    const s = para(1, 3);
    assert.ok(s.length >= 5, "needs the recorded takes in data/recordings");
    const r = run(s, gap);
    if (process.env.DEBUG) console.log("missed", r.missed, "pauses", r.pauses.map((p) => (p / r.sr).toFixed(2)).join(" "), "voice ends", r.bounds.map((b) => (b / r.sr - gap / 2).toFixed(2)).join(" "));
    console.log(`gap ${gap}s: ${s.length} sentences, ${r.pauses.length} pauses checked, ` +
      `${r.missed.length} breaks missed, learned s/letter ${r.pace.toFixed(3)}`);
    assert.equal(r.maxLeadOver, 0, "guide must never run past its lead");
    assert.equal(r.movedInSilence, 0, "guide must not move while the reader is silent");
    assert.equal(r.missed.length, 0, "every sentence break must trigger a position check");
  });
}

test("sync learns the pace, moves the guide forward, never back", () => {
  const f = new Follower();
  f.reset(weightsOf("That would be a promotion if it were not that".split(" ")));
  for (let k = 0; k < 30; k++) f.push(0.1, 2048, 48000); // ~1.3 s of speech
  const before = f.secPerUnit, shown = f.snapshot().you;
  f.sync(0.3); // the server says less is read: the reader is slower
  assert.ok(f.secPerUnit > before);
  assert.ok(Math.abs(f.fraction - 0.3) < 1e-9);
  assert.equal(f.snapshot().you, shown, "words already passed stay passed");
  f.sync(0.9); // further than shown: the guide jumps ahead
  assert.equal(f.snapshot().you, f.wordAt(0.9));
});

test("waits: a long pause mid-sentence does not end it", () => {
  const f = new Follower();
  f.reset(weightsOf("That would be a promotion if it were not that I remain as ridiculous".split(" ")));
  const sr = 48000, n = 2048;
  for (let k = 0; k < 10; k++) f.push(0.002, n, sr); // room noise
  for (let k = 0; k < 25; k++) f.push(0.1, n, sr); // ~1 s of speech: well under half
  let snap, ended = false;
  for (let k = 0; k < 50; k++) { snap = f.push(0.002, n, sr); ended ||= snap.fallbackEnd; } // 2 s silence
  assert.equal(ended, false);
  assert.equal(snap.state, "waiting");
  const held = snap.you;
  for (let k = 0; k < 10; k++) snap = f.push(0.1, n, sr);
  assert.ok(snap.you >= held);
});
