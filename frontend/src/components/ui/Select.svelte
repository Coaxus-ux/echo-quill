<script>
  // A listbox in the app's own style. options: [{ value, label, group? }].
  let { value, options, onchange, label, disabled = false, width = null } = $props();

  let open = $state(false);
  let active = $state(0);
  let btn;
  let list = $state();
  let pos = $state({ left: 0, top: 0, bottom: null, width: 0, maxHeight: 320 });
  const id = `sel-${Math.random().toString(36).slice(2, 8)}`;

  const current = $derived(options.find((o) => o.value === value));
  const groups = $derived.by(() => {
    const out = [];
    options.forEach((o, k) => {
      const g = o.group ?? "";
      if (!out.length || out[out.length - 1].name !== g) out.push({ name: g, items: [] });
      out[out.length - 1].items.push({ ...o, k });
    });
    return out;
  });

  function place() {
    const r = btn.getBoundingClientRect();
    const below = innerHeight - r.bottom, above = r.top;
    const up = below < 260 && above > below;
    pos = {
      left: Math.min(r.left, innerWidth - Math.max(r.width, 220) - 8),
      top: up ? null : r.bottom + 6,
      bottom: up ? innerHeight - r.top + 6 : null,
      width: Math.max(r.width, 220),
      maxHeight: Math.min(360, (up ? above : below) - 16),
    };
  }
  function show() {
    if (disabled) return;
    place();
    active = Math.max(0, options.findIndex((o) => o.value === value));
    open = true;
    queueMicrotask(() => list?.querySelector(`[data-k="${active}"]`)?.scrollIntoView({ block: "nearest" }));
  }
  function hide(focus = true) {
    open = false;
    if (focus) btn?.focus();
  }
  function pick(k) {
    const o = options[k];
    hide();
    if (o && o.value !== value) onchange(o.value);
  }
  function move(d) {
    active = (active + d + options.length) % options.length;
    list?.querySelector(`[data-k="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }
  function onkeydown(e) {
    if (!open) {
      if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) { e.preventDefault(); show(); }
      return;
    }
    if (e.key === "ArrowDown") { e.preventDefault(); move(1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); move(-1); }
    else if (e.key === "Home") { e.preventDefault(); active = 0; move(0); }
    else if (e.key === "End") { e.preventDefault(); active = options.length - 1; move(0); }
    else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(active); }
    else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); hide(); }
    else if (e.key === "Tab") hide(false);
  }
  function onWindowDown(e) {
    if (open && !btn.contains(e.target) && !list?.contains(e.target)) hide(false);
  }
</script>

<svelte:window onpointerdown={onWindowDown} onresize={() => open && place()} />

<button bind:this={btn} type="button" role="combobox" class="sel" class:open {disabled} data-own-keys
  style:width aria-haspopup="listbox" aria-expanded={open} aria-controls={id} aria-label={label}
  aria-activedescendant={open ? `${id}-${active}` : undefined}
  onclick={() => (open ? hide() : show())} {onkeydown}>
  <span class="cur">{current?.label ?? ""}</span>
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>
</button>

{#if open}
  <div bind:this={list} class="list" role="listbox" {id} aria-label={label} tabindex="-1" data-own-keys
    style:left="{pos.left}px" style:top={pos.top == null ? null : `${pos.top}px`}
    style:bottom={pos.bottom == null ? null : `${pos.bottom}px`}
    style:min-width="{pos.width}px" style:max-height="{pos.maxHeight}px">
    {#each groups as g}
      {#if g.name}<div class="group" role="presentation">{g.name}</div>{/if}
      {#each g.items as o (o.k)}
        <div id="{id}-{o.k}" data-k={o.k} class="opt" class:active={o.k === active} role="option"
          aria-selected={o.value === value} tabindex="-1"
          onpointerenter={() => (active = o.k)} onclick={() => pick(o.k)} onkeydown={() => {}}>
          <span>{o.label}</span>
          {#if o.value === value}
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5 10 17 19 7"/></svg>
          {/if}
        </div>
      {/each}
    {/each}
  </div>
{/if}

<style>
  .sel {
    display: inline-flex; align-items: center; justify-content: space-between; gap: 10px; max-width: 100%;
    min-height: 44px; padding: 0 12px 0 14px; border-radius: 8px; border: 1px solid var(--line);
    background: var(--panel); cursor: pointer; text-align: left;
  }
  .sel:hover:not(:disabled), .sel.open { border-color: var(--muted); }
  .sel:disabled { opacity: .5; cursor: default; }
  .cur { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
  .sel svg { flex: none; color: var(--muted); transition: transform .15s; }
  .sel.open svg { transform: rotate(180deg); }
  .list {
    position: fixed; z-index: 50; overflow-y: auto; padding: 6px; max-width: min(420px, calc(100vw - 16px));
    background: var(--panel); border: 1px solid var(--line); border-radius: 10px;
    box-shadow: 0 12px 32px rgb(0 0 0 / .18);
  }
  .group { padding: 10px 10px 4px; font-size: 12px; font-weight: 600; color: var(--muted); }
  .opt {
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
    min-height: 40px; padding: 0 10px; border-radius: 6px; cursor: pointer;
  }
  .opt.active { background: color-mix(in srgb, var(--ink) 9%, transparent); }
  .opt[aria-selected="true"] { font-weight: 600; }
</style>
