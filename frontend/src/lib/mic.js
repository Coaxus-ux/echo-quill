// Microphone capture through an AudioWorklet, plus WAV encoding.
import { Aborted } from "./api.js";

const WORKLET = `
class Tap extends AudioWorkletProcessor {
  constructor() { super(); this.buf = new Float32Array(2048); this.n = 0; }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (ch) {
      for (let i = 0; i < ch.length; i++) {
        this.buf[this.n++] = ch[i];
        if (this.n === this.buf.length) { this.port.postMessage(this.buf.slice(0)); this.n = 0; }
      }
    }
    return true;
  }
}
registerProcessor("tap", Tap);`;

export const rmsOf = (buf) => {
  let e = 0;
  for (let i = 0; i < buf.length; i++) e += buf[i] * buf[i];
  return Math.sqrt(e / buf.length);
};

// The key lets the UI translate it (mic.js stays free of UI imports for the tests).
const notHeard = () =>
  Object.assign(new Error("I didn't hear you. Check the microphone or speak a little louder."), { key: "errors.micNotHeard" });

export const mic = {
  ctx: null,
  listeners: new Set(),
  /** Set while a recording can be ended by the reader ("done" / space). */
  stop: null,
  get sampleRate() { return this.ctx?.sampleRate ?? 48000; },
  async init() {
    if (this.ctx) { if (this.ctx.state === "suspended") await this.ctx.resume(); return; }
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: false, autoGainControl: false, channelCount: 1 },
    });
    const ctx = new AudioContext();
    const url = URL.createObjectURL(new Blob([WORKLET], { type: "text/javascript" }));
    await ctx.audioWorklet.addModule(url);
    const node = new AudioWorkletNode(ctx, "tap");
    const mute = ctx.createGain();
    mute.gain.value = 0;
    ctx.createMediaStreamSource(stream).connect(node);
    node.connect(mute).connect(ctx.destination);
    node.port.onmessage = (e) => { for (const f of this.listeners) f(e.data); };
    this.ctx = ctx;
  },
  /**
   * Record until the speaker stops. Resolves with a WAV Blob.
   * hold: promise; no automatic stop before it settles (used while the reference plays).
   * startTimeout: seconds to wait for speech (Infinity: wait as long as it takes).
   * minVoiced: seconds of voice in one burst (gaps under 0.35 s) before it counts as
   *   speech, so a page turn or a cough does not start the take.
   * preRoll: seconds kept from before that burst began.
   * maxSec: longest reading, counted from when the speech starts.
   * confirmEnd: async (wav) => bool, asked at each pause longer than silenceSec;
   *   without a yes the recording ends anyway after hardSilence.
   * onLevel: called with 0..1 for a meter.
   */
  record(sig, {
    maxSec = 30, silenceSec = 1.0, startTimeout = 8, hold = null, onLevel = () => {},
    minVoiced = 0, preRoll = Infinity, confirmEnd = null, hardSilence = 3,
  } = {}) {
    return new Promise((resolve, reject) => {
      const sr = this.ctx.sampleRate;
      const chunks = [];
      let kept = 0, n = 0, floor = Infinity, spoke = false, onset = 0, silent = 0;
      let burstStart = null, burstVoiced = 0; // the voice heard so far, before it counts as speech
      let pauses = 0, asked = -1, released = !hold, done = false;
      hold?.then(() => { released = true; silent = 0; }, () => { released = true; });
      const finish = (ok) => {
        if (done) return;
        done = true;
        this.listeners.delete(onChunk);
        onLevel(0);
        this.stop = null;
        if (!ok) return;
        if (!spoke) return reject(notHeard());
        resolve(encodeWav(chunks, sr));
      };
      const onChunk = (buf) => {
        if (done) return;
        chunks.push(buf);
        kept += buf.length;
        n += buf.length;
        const dt = buf.length / sr;
        const rms = rmsOf(buf);
        onLevel(Math.min(1, rms * 6));
        if (n < sr * 0.4) { floor = Math.min(floor, rms); return; }
        const thr = Math.max(0.012, floor * 3.5);
        if (rms > thr) {
          if (silent > 0) pauses++;
          silent = 0;
          if (burstStart == null) burstStart = n - buf.length;
          burstVoiced += dt;
          if (!spoke && burstVoiced >= minVoiced) { spoke = true; onset = burstStart; }
        } else {
          silent += dt;
          if (!spoke && silent > 0.35) { burstStart = null; burstVoiced = 0; }
        }
        if (!spoke) { // drop what came long before the voice
          const from = (burstStart ?? n) - preRoll * sr;
          while (chunks.length > 1 && n - kept + chunks[0].length <= from) kept -= chunks.shift().length;
        }
        const t = n / sr;
        if (!spoke) {
          if (released && t > startTimeout) finish(true);
          return;
        }
        if ((n - onset) / sr > maxSec) return finish(true);
        if (!released || silent <= silenceSec) return;
        if (!confirmEnd || silent > hardSilence) return finish(true);
        if (asked === pauses) return;
        asked = pauses;
        const at = pauses;
        confirmEnd(encodeWav(chunks, sr)).then(
          (yes) => { if (yes && pauses === at && silent > 0) finish(true); },
          () => {}, // no answer: hardSilence ends it
        );
      };
      this.listeners.add(onChunk);
      this.stop = () => { spoke = spoke || n > sr * 0.5; finish(true); };
      sig?.addEventListener("abort", () => { finish(false); reject(new Aborted()); }, { once: true });
    });
  },
};

/** Audio since some point, kept as chunks; positions are sample offsets from its start. */
export class Take {
  constructor(chunks = []) { this.chunks = chunks; this.length = chunks.reduce((a, c) => a + c.length, 0); }
  push(c) { this.chunks.push(c); this.length += c.length; }
  /** Samples [a, b) as one array. */
  slice(a = 0, b = this.length) {
    a = Math.max(0, Math.min(a, this.length));
    b = Math.max(a, Math.min(b, this.length));
    const out = new Float32Array(b - a);
    let pos = 0, o = 0;
    for (const c of this.chunks) {
      const s = Math.max(a, pos), e = Math.min(b, pos + c.length);
      if (e > s) { out.set(c.subarray(s - pos, e - pos), o); o += e - s; }
      pos += c.length;
      if (pos >= b) break;
    }
    return out;
  }
}

export function encodeWav(chunks, sr) {
  const n = chunks.reduce((a, c) => a + c.length, 0);
  const buf = new ArrayBuffer(44 + n * 2);
  const v = new DataView(buf);
  const str = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
  str(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); str(8, "WAVE"); str(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, sr, true); v.setUint32(28, sr * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  str(36, "data"); v.setUint32(40, n * 2, true);
  let o = 44;
  for (const c of chunks) for (let i = 0; i < c.length; i++, o += 2) {
    const s = Math.max(-1, Math.min(1, c[i]));
    v.setInt16(o, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return new Blob([buf], { type: "audio/wav" });
}
