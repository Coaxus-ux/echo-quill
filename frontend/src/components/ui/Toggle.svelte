<script>
  // An on/off switch with its label; the whole row is the hit area.
  let { checked, onchange, disabled = false, children } = $props();
</script>

<button type="button" class="toggle" role="switch" aria-checked={checked} {disabled} onclick={() => onchange(!checked)}>
  <span class="knob" aria-hidden="true"><i></i></span>
  <span class="lab">{@render children()}</span>
</button>

<style>
  .toggle {
    display: flex; align-items: center; gap: 12px; min-height: 44px; padding: 4px 0; width: 100%;
    border: none; background: none; text-align: left; cursor: pointer;
  }
  .toggle:disabled { opacity: .5; cursor: default; }
  .knob {
    flex: none; position: relative; width: 38px; height: 22px; border-radius: 11px;
    background: color-mix(in srgb, var(--ink) 22%, transparent); transition: background-color .15s;
  }
  .knob i {
    position: absolute; top: 3px; left: 3px; width: 16px; height: 16px; border-radius: 50%;
    background: var(--panel); box-shadow: 0 1px 2px rgb(0 0 0 / .25); transition: transform .15s;
  }
  [aria-checked="true"] .knob { background: var(--ink); }
  [aria-checked="true"] .knob i { transform: translateX(16px); }
  .lab { line-height: 1.4; }
</style>
