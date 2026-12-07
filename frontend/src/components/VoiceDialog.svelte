<script>
  import { app, settings, saveSettings } from "../lib/store.svelte.js";
  import { api, postWav } from "../lib/api.js";
  import { mic } from "../lib/mic.js";
  import { stopRun, clearAudioCache } from "../lib/engine.svelte.js";
  import Modal from "./Modal.svelte";
  import Select from "./ui/Select.svelte";
  import { i18n, LOCALES, t, errText } from "../lib/i18n.svelte.js";

  let recording = $state(null); // AbortController while recording
  let busy = $state(false);
  let level = $state(0);
  let msg = $state({ text: "", err: false });

  const st = $derived(app.status);
  // The passage's language: the one picked, else the UI language, else English.
  const lang = $derived(!st ? "en" : [settings.enrolLang, i18n.locale, "en"].find((l) => l && l in st.enrol_texts));
  const langOptions = $derived(st ? Object.keys(st.enrol_texts).map((code) => ({
    value: code, label: LOCALES.find((l) => l.code === code)?.name ?? code,
  })) : []);

  $effect(() => {
    if (app.dialog === "voice") {
      stopRun();
      msg = { text: st?.voice_profile ? t("voice.saved") : "", err: false };
    }
  });

  async function rec() {
    if (recording) { mic.stop?.(); return; }
    recording = new AbortController();
    try {
      await mic.init();
      const t0 = Date.now();
      const tick = setInterval(() => (msg = { text: t("voice.recording", { s: Math.round((Date.now() - t0) / 1000) }), err: false }), 250);
      let wav;
      try {
        wav = await mic.record(recording.signal, { maxSec: 75, silenceSec: 4, startTimeout: 10, onLevel: (v) => (level = v) });
      } finally { clearInterval(tick); }
      busy = true;
      msg = { text: t("voice.analyzing"), err: false };
      const r = await postWav("/api/voice", wav);
      app.status = { ...app.status, voice_profile: r.id, voice_base: r.base_voice };
      settings.clone = true;
      saveSettings();
      clearAudioCache();
      msg = { text: t("voice.ready", { s: r.seconds }), err: false };
    } catch (e) {
      if (e.name !== "AbortError") msg = { text: errText(e), err: true };
    } finally {
      recording = null;
      busy = false;
    }
  }

  async function del() {
    await api("/api/voice", { method: "DELETE" });
    app.status = { ...app.status, voice_profile: null };
    settings.clone = false;
    saveSettings();
    clearAudioCache();
    msg = { text: t("voice.deleted"), err: false };
  }

  function close() {
    recording?.abort();
    recording = null;
    app.dialog = null;
  }
</script>

<Modal open={app.dialog === "voice"} onclose={close} label={t("voice.title")}>
  <form method="dialog" class="dlg">
    <h2>{t("voice.title")}</h2>
    <p>{t("voice.intro")}</p>
    <p class="note">{t("voice.note")}</p>
    <div class="row">
      <span class="muted">{t("voice.textIn")}</span>
      <Select label={t("voice.textIn")} value={lang} width="180px" options={langOptions}
        onchange={(v) => { settings.enrolLang = v; saveSettings(); }} />
    </div>
    {#if st}<blockquote>{st.enrol_texts[lang]}</blockquote>{/if}
    <div class="meter" aria-hidden="true"><i style:width="{Math.round(level * 100)}%"></i></div>
    <p class="status" class:err={msg.err} role="status">{msg.text}</p>
    <div class="row">
      <button type="button" class="btn primary" disabled={busy || !st?.clone_available} onclick={rec}>{recording ? t("voice.stop") : t("voice.record")}</button>
      {#if st?.voice_profile}<button type="button" class="btn" onclick={del}>{t("voice.delete")}</button>{/if}
      <span class="spacer"></span>
      <button class="btn" value="close">{t("common.close")}</button>
    </div>
    {#if st && !st.clone_available}<p class="note err">{t("errors.openvoice_missing")}</p>{/if}
  </form>
</Modal>

<style>
  blockquote { font-family: var(--serif); font-size: 18px; line-height: 1.6; margin: 0; padding: 12px 16px; background: var(--paper); border-radius: 8px; }
  .meter { height: 6px; background: var(--line); border-radius: 3px; overflow: hidden; }
  .meter i { display: block; height: 100%; background: var(--ink); transition: width .06s linear; }
  .status { min-height: 1.4em; color: var(--muted); }
  .status.err { color: var(--bad); }
</style>
