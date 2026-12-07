<script>
  // A slider drawn like the score bars: ink fill on a hairline track.
  let { value, min = 0, max = 1, step = 0.01, onchange, label, valuetext = null } = $props();
  let track;
  const pct = $derived(((value - min) / (max - min)) * 100);
  const round = (v) => Math.min(max, Math.max(min, Math.round((v - min) / step) * step + min));
  const set = (v) => { v = +round(v).toFixed(4); if (v !== value) onchange(v); };

  function fromPointer(e) {
    const r = track.getBoundingClientRect();
    set(min + ((e.clientX - r.left) / r.width) * (max - min));
  }
  function down(e) {
    e.currentTarget.setPointerCapture(e.pointerId);
    fromPointer(e);
  }
  function onkeydown(e) {
    const big = (max - min) / 10;
    const map = { ArrowRight: step, ArrowUp: step, ArrowLeft: -step, ArrowDown: -step, PageUp: big, PageDown: -big };
    if (e.key in map) { e.preventDefault(); set(value + map[e.key]); }
    else if (e.key === "Home") { e.preventDefault(); set(min); }
    else if (e.key === "End") { e.preventDefault(); set(max); }
  }
</script>

<div class="slider" role="slider" tabindex="0" data-own-keys aria-label={label}
  aria-valuemin={min} aria-valuemax={max} aria-valuenow={value} aria-valuetext={valuetext}
  onpointerdown={down} onpointermove={(e) => e.buttons && fromPointer(e)} {onkeydown}>
  <div class="track" bind:this={track}>
    <i style:width="{pct}%"></i>
    <b style:left="{pct}%"></b>
  </div>
</div>

<style>
  .slider { min-height: 44px; display: flex; align-items: center; cursor: pointer; touch-action: none; padding: 0 9px; border-radius: 8px; }
  .track { position: relative; flex: 1; height: 4px; background: var(--line); border-radius: 2px; }
  .track i { position: absolute; inset: 0 auto 0 0; background: var(--ink); border-radius: 2px; }
  .track b {
    position: absolute; top: 50%; width: 18px; height: 18px; margin: -9px 0 0 -9px; border-radius: 50%;
    background: var(--ink); border: 3px solid var(--panel); box-shadow: 0 0 0 1px var(--ink);
  }
  .slider:hover .track b { transform: scale(1.1); }
</style>
