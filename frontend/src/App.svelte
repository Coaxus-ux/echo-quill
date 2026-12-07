<script>
  import { onMount } from "svelte";
  import { app, settings } from "./lib/store.svelte.js";
  import { getJson } from "./lib/api.js";
  import { loadLibrary, openBook, finishNow, togglePlay, move } from "./lib/engine.svelte.js";
  import Library from "./components/Library.svelte";
  import Reader from "./components/Reader.svelte";
  import VoiceDialog from "./components/VoiceDialog.svelte";
  import ReportDialog from "./components/ReportDialog.svelte";
  import SettingsDialog from "./components/SettingsDialog.svelte";
  import Detail from "./components/Detail.svelte";
  import Guide from "./components/Guide.svelte";
  import { t, errText } from "./lib/i18n.svelte.js";

  let error = $state("");

  onMount(async () => {
    try {
      app.status = await getJson("/api/status");
      if (!app.status.engines[settings.engine]?.voices[settings.voice]) {
        settings.engine = "kokoro";
        settings.voice = "af_heart";
      }
      if (!app.status.voice_profile) settings.clone = false;
      await loadLibrary();
      // First run: the getting-started guide instead of reopening a book.
      if (!localStorage.getItem("ph-guide-done")) {
        app.guide = true;
        return;
      }
      const last = localStorage.getItem("ph-last-book");
      if (last) openBook(last).catch(() => localStorage.removeItem("ph-last-book"));
    } catch (e) {
      error = t("errors.connect", { detail: errText(e) });
    }
  });

  // Space and arrows belong to the reader, even when a button has focus.
  function onkeydown(e) {
    if (document.querySelector("dialog[open]") || app.view !== "reader" || app.guide) return;
    if (e.target.closest("input, select, textarea, [data-own-keys]")) return;
    if (e.target.closest("button, a") && e.key !== " ") return;
    if (e.key === " ") { e.preventDefault(); app.running || app.canFinish ? finishNow() : togglePlay(); }
    else if (e.key === "ArrowRight") { e.preventDefault(); move(1); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); move(-1); }
  }
  function onkeyup(e) {
    if (e.key === " " && !document.querySelector("dialog[open]") && e.target.closest("button")) e.preventDefault();
  }
</script>

<svelte:window {onkeydown} {onkeyup} />

{#if error}
  <p class="fatal err" role="alert">{error}</p>
{/if}
{#if app.guide}
  <Guide />
{:else if app.view === "reader" && app.book}
  <Reader />
{:else}
  <Library />
{/if}

<VoiceDialog />
<ReportDialog />
<SettingsDialog />
<Detail />

<style>
  .fatal { padding: 16px 28px; margin: 0; }
</style>
