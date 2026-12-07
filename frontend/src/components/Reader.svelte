<script>
  import { app, chapter, settings } from "../lib/store.svelte.js";
  import { openChapter, leaveBook, stopRun } from "../lib/engine.svelte.js";
  import Stage from "./Stage.svelte";
  import Rail from "./Rail.svelte";
  import Player from "./Player.svelte";
  import Select from "./ui/Select.svelte";
  import { t } from "../lib/i18n.svelte.js";

  // Follow mode: [title, hint] keys by guide state; a null hint shows the lead.
  const FOLLOW = {
    idle: ["reader.followIdle", "reader.followIdleHint"],
    reading: ["reader.followReading", null],
    waiting: ["reader.followWaiting", "reader.followWaitingHint"],
  };
  const pausedHint = () => {
    if (settings.mode === "follow") return t("reader.pausedFollow");
    if (settings.mode === "repeat") return t("reader.pausedRepeat", { score: settings.passScore });
    return t("reader.pausedDefault");
  };
  const status = $derived.by(() => {
    const m = app.message;
    if (m.key || m.text) return { title: m.key ? t(m.key, m.params) : m.text, hint: "", kind: m.kind };
    if (!app.running) return { title: t("reader.paused"), hint: pausedHint(), kind: "" };
    if (settings.mode === "follow") {
      const [title, hint] = FOLLOW[app.live.state] ?? FOLLOW.idle;
      const lead = t("reader.words", { count: settings.lead });
      return { title: t(title), hint: hint ? t(hint) : t("reader.leadHint", { lead }), kind: app.live.state };
    }
    return { title: "", hint: "", kind: "" };
  });
  const sum = $derived(app.sessionScores.length);

  function openReport() { stopRun(); app.dialog = "report"; }
</script>

<div class="reader">
<header class="top">
  <button class="link back" type="button" onclick={leaveBook}>{t("reader.library")}</button>
  <div class="title">
    <span class="t">{app.book.title}</span>
    <span class="muted small">{app.book.author || t("common.unknownAuthor")}</span>
  </div>
  <div class="chap">
    <Select label={t("reader.section")} value={app.ch} width="100%" onchange={(v) => openChapter(v, 0)}
      options={app.book.chapters.map((c, k) => ({ value: k, label: `${k + 1}. ${c.title}` }))} />
  </div>
  <button class="btn" type="button" onclick={() => (app.dialog = "voice")}>{t("library.myVoice")}</button>
  <button class="btn primary" type="button" disabled={!sum} onclick={openReport}>{t("reader.endSession")}</button>
</header>

<div class="body">
  <main class="stage-wrap" data-scroller>
    <div class="state" role="status" aria-live="polite">
      <span class="st {status.kind}">{status.title}</span>
      {#if status.hint}<span class="muted">{status.hint}</span>{/if}
      {#if app.running && (settings.mode === "follow" || app.canFinish)}
        <span class="meter" aria-hidden="true"><i style:width="{Math.round(app.level * 100)}%"></i></span>
      {/if}
    </div>
    {#if chapter.flat.length}
      <Stage />
    {:else}
      <p class="muted">{t("reader.emptySection")}</p>
    {/if}
  </main>
  <Rail />
</div>

<Player />
</div>

<style>
  /* The page never scrolls: only the lyrics (and the notes) do, so the header
     and the player stay put while the text moves under them. */
  .reader { height: 100vh; height: 100dvh; display: flex; flex-direction: column; overflow: hidden; }
  .top { flex: none; display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; padding: 8px 28px; border-bottom: 1px solid var(--line); background: var(--paper); }
  .back { padding-left: 0; color: var(--ink); font-weight: 600; text-decoration: none; }
  .title { display: flex; flex-direction: column; min-width: 0; flex: 1 1 220px; }
  .title .t { font-family: var(--serif); font-size: 17px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .small { font-size: 13px; }
  .chap { width: 280px; max-width: 100%; }
  .body { flex: 1; min-height: 0; display: flex; }
  .stage-wrap { flex: 1; min-width: 0; overflow-y: auto; position: relative; padding: 0 56px; overscroll-behavior: contain; scrollbar-width: none; }
  .stage-wrap::-webkit-scrollbar { display: none; }
  .state { position: sticky; top: 0; z-index: 2; display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 12px;
    min-height: 56px; padding: 16px 0 12px; background: var(--paper); }
  /* Opaque behind the text (a hint can wrap to two lines), fading out below it. */
  .state::after { content: ""; position: absolute; left: 0; right: 0; top: 100%; height: 20px; pointer-events: none;
    background: linear-gradient(var(--paper), transparent); }
  .st { font-weight: 600; font-size: 16px; }
  .st.waiting { color: var(--mid); }
  .st.err { color: var(--bad); }
  .st.rec { color: var(--bad); }
  .meter { width: 72px; height: 4px; background: var(--line); border-radius: 2px; overflow: hidden; align-self: center; }
  .meter i { display: block; height: 100%; background: var(--ink); transition: width .06s linear; }
  @media (max-width: 760px) {
    .top { padding: 8px 16px; }
    .stage-wrap { padding: 0 20px; }
    .chap { order: 5; flex: 1 1 100%; width: 100%; }
  }
</style>
