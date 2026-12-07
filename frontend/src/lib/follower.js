// Follows a reader from mic loudness alone, which cannot tell a comma from a full stop: at each
// pause the engine aligns the take on the server and calls sync(); `fallbackEnd` is for when that fails.

export const DEFAULTS = {
  secPerUnit: 0.048, // starting guess: voiced seconds per letter (real takes: 0.032-0.064)
  lead: 2, // words the guide keeps ahead of the reader
  pauseAfter: 0.4, // silence that counts as a pause worth checking
  waitAfter: 0.6, // silence before the guide says "waiting for you"
  // Fallback only (server unreachable):
  endSilence: 0.6,
  minDoneFrac: 0.8,
  minThreshold: 0.012,
};

/** One weight per display token: its letter count (a rough phoneme count). */
export function weightsOf(tokens) {
  return tokens.map((t) => Math.max(1, (t.match(/[\p{L}\p{N}]/gu) || []).length));
}

export class Follower {
  constructor(opts = {}) {
    this.o = { ...DEFAULTS, ...opts };
    this.secPerUnit = this.o.secPerUnit;
    this.floor = null;
    this.samples = 0;
    this.reset([]);
  }

  /** Start a sentence. carryVoiced: speech already heard that belongs to it. */
  reset(weights, carryVoiced = 0) {
    this.weights = weights;
    this.cum = [];
    let c = 0;
    for (const w of weights) this.cum.push((c += w));
    this.total = c || 1;
    this.voiced = carryVoiced;
    this.spoke = carryVoiced > 0;
    this.silence = 0;
    this.silenceStart = null; // sample position where the current pause began
    this.pauseReported = false;
    this.reached = 0; // furthest word shown: the guide never goes back
  }

  get fraction() {
    return this.voiced / (this.total * this.secPerUnit);
  }

  /** Word index reached at a given fraction of the sentence (0..n). */
  wordAt(fraction = this.fraction) {
    const units = fraction * this.total;
    let k = 0;
    while (k < this.cum.length && this.cum[k] <= units) k++;
    return k;
  }

  /**
   * Feed one chunk of microphone audio, as its RMS level and length.
   * `pause` is true once per pause, when the engine should check the position.
   * `fallbackEnd` is true when, without the server, the sentence looks done.
   */
  push(rms, nSamples, sampleRate) {
    const dt = nSamples / sampleRate;
    const start = this.samples;
    this.samples += nSamples;
    // Noise floor: drops to quiet levels fast, creeps up slowly.
    if (this.floor == null) this.floor = Math.min(rms, 0.004); // the reader may already be talking
    else if (rms < this.floor) this.floor = this.floor * 0.7 + rms * 0.3;
    else this.floor *= 1 + 0.08 * dt;
    const thr = Math.max(this.o.minThreshold, this.floor * 3.5);
    const voiced = rms > thr;

    let pause = false;
    if (voiced) {
      this.voiced += dt;
      this.spoke = true;
      this.silence = 0;
      this.silenceStart = null;
      this.pauseReported = false;
    } else {
      if (this.silenceStart == null) this.silenceStart = start;
      this.silence += dt;
      if (this.spoke && !this.pauseReported && this.silence >= this.o.pauseAfter) {
        pause = this.pauseReported = true;
      }
    }
    const fallbackEnd = !voiced && this.spoke && this.fraction >= this.o.minDoneFrac && this.silence >= this.o.endSilence;
    return { ...this.snapshot(), voiced, level: rms, pause, fallbackEnd };
  }

  /**
   * Moves the estimate to the fraction the server measured (0..1+) and learns the
   * reader's pace from it. A lower answer slows the guide; passed words stay passed.
   */
  sync(fraction) {
    if (fraction > 0.25 && this.voiced > 0.4) {
      const spu = this.voiced / (fraction * this.total);
      const ratio = spu / this.secPerUnit;
      if (ratio > 0.4 && ratio < 2.5) this.secPerUnit = clamp(this.secPerUnit * 0.7 + spu * 0.3, 0.025, 0.2);
    }
    this.voiced = Math.max(0, fraction) * this.total * this.secPerUnit;
  }

  /** Sample position where the current pause began (or now). */
  get pauseSample() {
    return this.silenceStart ?? this.samples;
  }

  snapshot() {
    const n = this.weights.length;
    const you = (this.reached = Math.max(this.reached, Math.min(n, this.wordAt())));
    let state = "idle";
    if (this.spoke) state = this.silence >= this.o.waitAfter ? "waiting" : "reading";
    return {
      you, // words before this index are read
      guide: Math.min(n, you + this.o.lead), // words from `you` up to here are the guide
      state,
      fraction: Math.min(1, this.fraction),
      pace: DEFAULTS.secPerUnit / this.secPerUnit, // >1: faster than the starting guess
    };
  }
}

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
