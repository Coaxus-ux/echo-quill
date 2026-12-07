<script>
  // Log-mel spectrogram as a paper-toned image; with words, a strip under it.
  import { band } from "../lib/text.js";
  let { spec, words = null, height = 90, label } = $props();
  let canvas;
  let width = $state(0);

  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  $effect(() => {
    const w = width, h = height;
    if (!canvas || !w) return;
    canvas.width = w * devicePixelRatio;
    canvas.height = h * devicePixelRatio;
    const g = canvas.getContext("2d");
    g.scale(devicePixelRatio, devicePixelRatio);
    if (!spec?.length) return;
    const flat = spec.flat().sort((a, b) => a - b);
    const lo = flat[Math.floor(flat.length * 0.05)], hi = flat[Math.floor(flat.length * 0.99)];
    const nb = spec[0].length;
    const img = g.createImageData(spec.length, nb);
    const dark = matchMedia("(prefers-color-scheme: dark)").matches;
    for (let x = 0; x < spec.length; x++) for (let b = 0; b < nb; b++) {
      const t = Math.max(0, Math.min(1, (spec[x][b] - lo) / (hi - lo)));
      const v = dark ? 27 + t * 210 : 247 - t * 220;
      const o = ((nb - 1 - b) * spec.length + x) * 4;
      img.data[o] = v; img.data[o + 1] = v * 0.98; img.data[o + 2] = v * 0.94; img.data[o + 3] = 255;
    }
    const tmp = new OffscreenCanvas(spec.length, nb);
    tmp.getContext("2d").putImageData(img, 0, 0);
    g.imageSmoothingEnabled = true;
    g.drawImage(tmp, 0, 0, w, h - (words ? 16 : 0));
    if (words) {
      const total = spec.length * 2;
      g.font = `12px ${css("--sans")}`;
      g.textBaseline = "bottom";
      for (const wd of words) {
        const x0 = (wd.start / total) * w, x1 = (wd.end / total) * w;
        g.fillStyle = css(`--${{ g: "good", m: "mid", b: "bad" }[band(wd.score)]}`);
        g.fillRect(x0 + 1, h - 16, Math.max(1, x1 - x0 - 2), 3);
        if (x1 - x0 > g.measureText(wd.word).width + 2) {
          g.fillStyle = css("--ink");
          g.fillText(wd.word, x0 + 1, h);
        }
      }
    }
  });
</script>

<div bind:clientWidth={width} role="img" aria-label={label}>
  <canvas bind:this={canvas} style:height="{height}px"></canvas>
</div>

<style>
  canvas { width: 100%; display: block; border-radius: 6px; }
</style>
