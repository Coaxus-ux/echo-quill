import { weightsOf } from "./follower.js";

/** A chapter as a flat list of sentences, each split into display words. */
export function flatten(chapter) {
  const out = [];
  chapter.paragraphs.forEach((para, p) => {
    para.sentences.forEach((text, s) => {
      const tokens = text.split(/\s+/).filter(Boolean);
      out.push({ i: out.length, p, s, text, tokens, weights: weightsOf(tokens), heading: !!para.heading, first: s === 0 });
    });
  });
  return out;
}

/** Word index reached at `fraction` of a sentence, by letter weights. */
export function wordAtFraction(weights, fraction) {
  const total = weights.reduce((a, b) => a + b, 0) || 1;
  let c = 0, k = 0;
  while (k < weights.length && (c += weights[k]) <= fraction * total) k++;
  return k;
}

export const band = (v) => (v >= 70 ? "g" : v >= 45 ? "m" : "b");

/** False when the microphone caught the take too badly for its score to mean anything. */
export const trusted = (res) => res.quality?.reliable !== false;

/** The score as shown: a dash for a take that does not count. */
export const shownScore = (res) => (trusted(res) ? String(Math.round(res.score)) : "–");

/** Colour band of a score, or "x" (no colour) for a take that does not count. */
export const scoreBand = (res) => (trusted(res) ? band(res.score) : "x");
