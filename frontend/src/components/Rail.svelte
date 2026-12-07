<script>
  // Feedback for the last sentence scored. Scores arrive a few seconds after
  // each sentence, while the reader goes on.
  import { app, chapter, results, settings } from "../lib/store.svelte.js";
  import { scoreBand, shownScore } from "../lib/text.js";
  import { getAudio, playUrl, stopRun } from "../lib/engine.svelte.js";
  import Scores from "./Scores.svelte";
  import { t } from "../lib/i18n.svelte.js";

  const i = $derived(app.latest);
  const res = $derived(i == null ? null : results.byIdx[i]);
  const n = $derived(app.sessionScores.length);
  const mean = $derived(n ? Math.round(app.sessionScores.reduce((a, b) => a + b, 0) / n) : 0);

  async function playRef() {
    if (app.running) stopRun();
    try { await playUrl(await getAudio(i)); } catch {}
  }
  function playMe() {
    if (app.running) stopRun();
    playUrl(`/api/recordings/${res.recording}`).catch(() => {});
  }
</script>

<aside class="rail" aria-label={t("rail.label")}>
  {#if res}
    <h2>{t("rail.lastScored")}</h2>
    <p class="sent">{chapter.flat[i]?.text ?? res.text}</p>
    <div class="big"><span class="n score-{scoreBand(res)}">{shownScore(res)}</span><span class="muted">/100</span></div>
    <Scores {res} />
    <div class="row">
      <button class="btn quiet" type="button" onclick={playRef}>{t("actions.hearReference")}</button>
      <button class="btn quiet" type="button" onclick={playMe}>{t("actions.hearMe")}</button>
      <button class="link" type="button" onclick={() => (app.detail = i)}>{t("actions.seeDetail")}</button>
    </div>
  {:else}
    <h2>{t("rail.scores")}</h2>
    <p class="muted empty">{settings.mode === "follow" ? t("rail.emptyFollow") : t("rail.emptyOther")}</p>
  {/if}
  {#if n}
    <p class="note session">{t("rail.session", { count: n, mean })}</p>
  {/if}
</aside>

<style>
  .rail {
    flex: 0 0 340px; overflow-y: auto;
    border-left: 1px solid var(--line); background: var(--panel); padding: 28px 24px;
    display: flex; flex-direction: column; gap: 16px;
  }
  h2 { margin: 0; font-size: 13px; font-weight: 600; color: var(--muted); }
  .sent { margin: 0; font-family: var(--serif); font-size: 17px; line-height: 1.5; }
  .big { display: flex; align-items: baseline; gap: 6px; }
  .big .n { font-family: var(--serif); font-size: 56px; line-height: 1; font-weight: 500; font-variant-numeric: tabular-nums; }
  .empty { margin: 0; line-height: 1.5; }
  .session { margin: 0; padding-top: 14px; border-top: 1px solid var(--line); }
  @media (max-width: 900px) {
    .rail { display: none; } /* on narrow screens the scores sit beside each line; a tap opens the detail */
  }
</style>
