<script>
  // The chapter as lyrics: every sentence on its own line, the current one
  // large, kept a third of the way down the screen as the reader advances.
  import { tick } from "svelte";
  import { app, chapter, results, settings } from "../lib/store.svelte.js";
  import { scoreBand, shownScore, trusted } from "../lib/text.js";
  import { jumpTo, setCursor } from "../lib/engine.svelte.js";
  import { t } from "../lib/i18n.svelte.js";

  let rows = [];

  $effect(() => {
    const i = app.idx;
    chapter.flat; // re-run on a new chapter
    tick().then(() => {
      const el = rows[i];
      const box = el?.closest("[data-scroller]");
      if (!box) return;
      const top = el.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop - box.clientHeight * 0.3;
      const smooth = !matchMedia("(prefers-reduced-motion: reduce)").matches;
      box.scrollTo({ top: Math.max(0, top), behavior: smooth ? "smooth" : "auto" });
    });
  });

  // Word state in the current sentence: read, guide (where to look next), ahead.
  function wordClass(k) {
    const live = app.live;
    if (live.i !== app.idx) return app.running ? "ahead" : "";
    if (k < live.you) return "read";
    if (k < live.guide) return "guide";
    return "ahead";
  }

  function pick(i) {
    if (app.running) jumpTo(i);
    else setCursor(i);
  }
</script>

<ol class="lyrics">
  {#each chapter.flat as s (s.i)}
    {@const d = s.i - app.idx}
    {@const r = results.byIdx[s.i]}
    <li bind:this={rows[s.i]} class="line" class:para={s.first && s.i > 0} class:heading={s.heading}
      class:cur={d === 0} class:past={d < 0} class:next={d === 1} class:far={d > 1}>
      <span class="gutter">
        {#if r}
          <button type="button" class="score score-{scoreBand(r)}" title={t("actions.seeDetail")}
            aria-label={trusted(r) ? t("actions.scoreDetail", { n: shownScore(r) }) : t("report.notCounted")}
            onclick={() => (app.detail = s.i)}>{shownScore(r)}</button>
        {:else if d === 0}
          <span class="now">{t("actions.now")}</span>
        {/if}
      </span>
      <button type="button" class="text" onclick={() => pick(s.i)} aria-current={d === 0 ? "true" : undefined}>
        {#if d === 0}
          {#each s.tokens as w, k}<span class="w {wordClass(k)}">{w}</span>{" "}{/each}
        {:else}
          {s.text}
        {/if}
      </button>
    </li>
  {/each}
</ol>
<div class="tail" aria-hidden="true"></div>

<style>
  .lyrics { list-style: none; margin: 0; padding: 8px 0 0; max-width: 860px; font-family: var(--serif); }
  .line { display: grid; grid-template-columns: 52px minmax(0, 1fr); align-items: baseline; margin: 0 0 14px; }
  .line.para { margin-top: 30px; }
  .gutter { font-family: var(--sans); font-size: 14px; }
  .now { font-size: 13px; color: var(--muted); }
  .score { border: none; background: none; padding: 6px 4px; min-width: 36px; min-height: 36px; font-weight: 600; cursor: pointer; border-radius: 6px; text-align: left; }
  .score:hover { background: color-mix(in srgb, var(--ink) 8%, transparent); }
  .text {
    border: none; background: none; padding: 2px 0; margin: 0; text-align: left; cursor: pointer;
    font-family: var(--serif); font-size: 28px; line-height: 1.5; color: inherit; border-radius: 4px;
  }
  .past .text { color: var(--past); }
  .next .text { color: var(--muted); }
  .far .text { color: var(--muted); }
  .heading .text { font-weight: 600; }
  .line:not(.cur) .text:hover { color: var(--ink); }
  /* Same size and spacing as every other line: changing them would reflow the
     text under the scroll and make it jump. */
  .cur .text { color: var(--ink); cursor: default; }
  .w { border-radius: 4px; transition: background-color .18s, color .18s, box-shadow .18s; }
  .w.read { color: var(--ink); }
  .w.guide { color: var(--ink); background: var(--hi); box-shadow: 0 0 0 3px var(--hi); }
  .w.ahead { color: var(--ahead); }
  .tail { height: 65%; min-height: 50vh; }
  @media (max-width: 760px) {
    .line { grid-template-columns: 40px minmax(0, 1fr); }
    .text { font-size: 23px; }
  }
</style>
