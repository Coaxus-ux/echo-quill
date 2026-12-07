<script>
  // One choice out of a few, as joined buttons. options: [{ value, label }].
  let { value, options, onchange, label } = $props();
  let root;
  function onkeydown(e) {
    const k = options.findIndex((o) => o.value === value);
    const d = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!d) return;
    e.preventDefault();
    const n = (k + d + options.length) % options.length;
    onchange(options[n].value);
    root.querySelectorAll("button")[n].focus();
  }
</script>

<div class="seg" role="radiogroup" tabindex="-1" aria-label={label} bind:this={root} data-own-keys {onkeydown}>
  {#each options as o}
    <button type="button" role="radio" aria-checked={o.value === value} tabindex={o.value === value ? 0 : -1}
      onclick={() => onchange(o.value)}>{o.label}</button>
  {/each}
</div>

<style>
  .seg { display: inline-flex; padding: 3px; gap: 3px; border-radius: 10px; background: color-mix(in srgb, var(--ink) 7%, transparent); }
  button { min-height: 38px; padding: 0 16px; border: none; border-radius: 7px; background: none; cursor: pointer; color: var(--muted); }
  button[aria-checked="true"] { background: var(--panel); color: var(--ink); font-weight: 600; box-shadow: 0 1px 2px rgb(0 0 0 / .12); }
</style>
