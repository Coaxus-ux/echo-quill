<script>
  import { app, chapter, results, settings } from "../lib/store.svelte.js";
  import { scoreBand, shownScore } from "../lib/text.js";
  import { getAudio, playUrl, runFrom, stopRun } from "../lib/engine.svelte.js";
  import Modal from "./Modal.svelte";
  import Scores from "./Scores.svelte";
  import Spectro from "./Spectro.svelte";
  import { t, num } from "../lib/i18n.svelte.js";

  const i = $derived(app.detail);
  const res = $derived(i == null ? null : results.byIdx[i]);
  const ratio = $derived(res?.duration_ratio);

  let pathCanvas = $state();
  let pathWidth = $state(0);
  $effect(() => {
    const w = pathWidth, c = pathCanvas;
    if (!c || !w || !res) return;
    const h = 36;
    c.width = w * devicePixelRatio; c.height = h * devicePixelRatio;
    const g = c.getContext("2d");
    g.scale(devicePixelRatio, devicePixelRatio);
    g.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue("--muted");
    g.globalAlpha = 0.5;
    const nr = res.ref_spec.length * 2, nu = res.user_spec.length * 2;
    const every = Math.max(1, Math.floor(res.path.length / 40));
    for (let k = 0; k < res.path.length; k += every) {
      const [a, b] = res.path[k];
      g.beginPath(); g.moveTo((a / nr) * w, 0); g.lineTo((b / nu) * w, h); g.stroke();
    }
  });

  async function playRef() { if (app.running) stopRun(); try { await playUrl(await getAudio(i)); } catch {} }
  function playMe() { if (app.running) stopRun(); playUrl(`/api/recordings/${res.recording}`).catch(() => {}); }
  function retry() {
    const k = i;
    app.detail = null;
    runFrom(k, { once: true, mode: ["listen", "follow"].includes(settings.mode) ? "repeat" : settings.mode });
  }
</script>

<Modal open={res != null} side onclose={() => (app.detail = null)} label={t("detail.label")}>
  <form method="dialog" class="drawer">
    <div class="head">
      <h2>{t("detail.heading", { n: i + 1 })}</h2>
      <button class="icon-btn" value="close" aria-label={t("detail.close")}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>
      </button>
    </div>
    <p class="words">
      {#each res.words as w}<span class="w">{w.word}<span class="ipa">/{w.ipa}/</span></span>{" "}{/each}
    </p>
    <p class="note">{t("detail.ipaNote")}</p>

    <div class="scoreline">
      <div class="big"><span class="n score-{scoreBand(res)}">{shownScore(res)}</span><span class="muted">/100</span></div>
      <div class="subs-wrap"><Scores {res} /></div>
    </div>

    <div class="spec">
      <span class="lab">{t("detail.reference")}</span>
      <Spectro spec={res.ref_spec} words={res.words} label={t("detail.refSpectro")} />
      <div bind:clientWidth={pathWidth}><canvas bind:this={pathCanvas} class="path" aria-hidden="true"></canvas></div>
      <Spectro spec={res.user_spec} label={t("detail.userSpectro")} />
      <span class="lab">{t("detail.you")}{ratio ? ` · ${ratio > 1 ? t("detail.slower", { x: num(ratio, 2) }) : t("detail.faster", { x: num(1 / ratio, 2) })}` : ""}</span>
    </div>

    <div class="row">
      <button type="button" class="btn primary" onclick={playRef}>{t("actions.hearReference")}</button>
      <button type="button" class="btn quiet" onclick={playMe}>{t("actions.hearMe")}</button>
      <button type="button" class="btn quiet" onclick={retry}>{t("detail.retry")}</button>
    </div>
    <p class="note">
      {res.ref_mode !== "plain" ? t("detail.noteClone") : t("detail.notePlain")}
    </p>
  </form>
</Modal>

<style>
  .drawer { padding: 24px 28px; display: flex; flex-direction: column; gap: 18px; }
  .head { display: flex; align-items: center; justify-content: space-between; }
  h2 { margin: 0; font-size: 13px; font-weight: 600; color: var(--muted); }
  .words { margin: 0; font-family: var(--serif); font-size: 26px; line-height: 1.3; display: flex; flex-wrap: wrap; gap: 10px 12px; }
  .w { display: inline-flex; flex-direction: column; }
  .w .ipa { font-size: 14px; color: var(--muted); }
  .note { margin: -8px 0 0; }
  .scoreline { display: flex; gap: 24px; align-items: center; flex-wrap: wrap; }
  .big { display: flex; align-items: baseline; gap: 6px; }
  .big .n { font-family: var(--serif); font-size: 60px; line-height: 1; font-weight: 500; font-variant-numeric: tabular-nums; }
  .subs-wrap { flex: 1 1 240px; }
  .spec { display: flex; flex-direction: column; gap: 4px; }
  .lab { font-size: 12px; color: var(--muted); }
  .path { width: 100%; height: 36px; display: block; }
  .row .btn { min-width: 0; }
</style>
