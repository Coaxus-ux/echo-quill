<script>
  import { app, chapter, settings, saveSettings, MODES } from "../lib/store.svelte.js";
  import { togglePlay, move, stopRun, finishNow } from "../lib/engine.svelte.js";
  import Select from "./ui/Select.svelte";
  import { t, num } from "../lib/i18n.svelte.js";

  const n = $derived(chapter.flat.length);
  const playing = $derived(app.running && !(settings.mode === "listen" && app.paused));
  const pace = $derived(app.live.pace ?? 1);

  function setMode(v) {
    stopRun();
    settings.mode = v;
    saveSettings();
  }
</script>

<footer class="player">
  <div class="transport">
    <button class="icon-btn" type="button" aria-label={t("player.prev")} disabled={app.idx <= 0} onclick={() => move(-1)}>
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6 10 12l8 6V6Z"/><path d="M6 6v12"/></svg>
    </button>
    <button class="play" type="button" aria-label={playing ? t("player.pause") : t("player.play")} onclick={togglePlay}>
      {#if playing}
        <svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 5h4v14H7zM13 5h4v14h-4z"/></svg>
      {:else}
        <svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>
      {/if}
    </button>
    <button class="icon-btn" type="button" aria-label={t("player.next")} disabled={app.idx >= n - 1} onclick={() => move(1)}>
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 6 8 6-8 6V6Z"/><path d="M18 6v12"/></svg>
    </button>
  </div>

  <div class="progress">
    <div class="labels"><span>{t("player.section", { n: app.ch + 1 })}</span><span class="tnum">{app.idx + 1} / {n}</span></div>
    <div class="track"><i style:width="{n ? ((app.idx + 1) / n) * 100 : 0}%"></i></div>
  </div>

  {#if settings.mode === "follow"}
    <div class="readout">
      <span class="muted small">{t("player.pace")}</span>
      <span class="tnum v">{t("player.paceValue", { pace: num(pace, 2), lead: settings.lead })}</span>
    </div>
    {#if app.running}
      <button class="btn" type="button" onclick={finishNow}>{t("player.finishedSentence")} <kbd>{t("common.space")}</kbd></button>
    {/if}
  {:else}
    {#if settings.mode === "repeat"}
      <div class="readout">
        <span class="muted small">{t("player.toPass")}</span>
        <span class="tnum v">{settings.passScore}/100{#if app.retry?.i === app.idx} · {t("player.soFar", { got: app.retry.got })}{/if}</span>
      </div>
    {/if}
    {#if app.canFinish}
      <button class="btn primary" type="button" onclick={finishNow}>{t("player.finishedReading")} <kbd>{t("common.space")}</kbd></button>
    {/if}
    {#if app.running && app.retry?.i === app.idx && app.idx < n - 1}
      <button class="btn" type="button" onclick={() => move(1)}>{t("player.skip")} <kbd>→</kbd></button>
    {/if}
  {/if}

  <div class="mode">
    <span class="muted" aria-hidden="true">{t("player.mode")}</span>
    <Select label={t("player.mode")} value={settings.mode} onchange={setMode} width="270px"
      options={MODES.map((id) => ({ value: id, label: t(`modes.${id}.label`) }))} />
  </div>
  <button class="btn" type="button" onclick={() => (app.dialog = "settings")}>{t("player.settings")}</button>
</footer>

<style>
  .player {
    position: sticky; bottom: 0; z-index: 5; background: var(--panel); border-top: 1px solid var(--line);
    padding: 10px 28px; display: flex; flex-wrap: wrap; align-items: center; gap: 10px 24px;
  }
  .transport { display: flex; align-items: center; gap: 6px; }
  .play {
    width: 56px; height: 56px; border: none; border-radius: 28px; background: var(--btn); color: var(--btn-ink);
    display: grid; place-items: center; cursor: pointer;
  }
  .progress { flex: 1 1 200px; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
  .labels { display: flex; justify-content: space-between; font-size: 13px; color: var(--muted); }
  .track { height: 4px; background: var(--line); border-radius: 2px; overflow: hidden; }
  .track i { display: block; height: 100%; background: var(--ink); }
  .readout { display: flex; flex-direction: column; gap: 1px; min-width: 140px; }
  .readout .v { font-weight: 600; }
  .small { font-size: 13px; }
  .mode { display: flex; align-items: center; gap: 8px; }

  kbd { font: 12px var(--sans); border: 1px solid currentColor; border-radius: 4px; padding: 0 4px; opacity: .7; }
  @media (max-width: 760px) {
    .player { padding: 8px 14px; gap: 8px 14px; }
    .progress { order: -1; flex-basis: 100%; }
    .mode .muted { display: none; }
    .mode :global(.sel) { width: 190px !important; }
  }
</style>
