<script>
  import { app, settings, saveSettings } from "../lib/store.svelte.js";
  import { stopRun, clearAudioCache } from "../lib/engine.svelte.js";
  import Modal from "./Modal.svelte";
  import Select from "./ui/Select.svelte";
  import Slider from "./ui/Slider.svelte";
  import Toggle from "./ui/Toggle.svelte";
  import LanguageSelect from "./ui/LanguageSelect.svelte";
  import { t } from "../lib/i18n.svelte.js";

  const st = $derived(app.status);
  // With cloning on, Kokoro uses the base voice nearest the learner's timbre.
  const autoVoice = $derived(settings.clone && !!st?.voice_profile && settings.engine === "kokoro");
  const voiceValue = $derived(autoVoice && st?.voice_base ? `kokoro:${st.voice_base}` : `${settings.engine}:${settings.voice}`);

  function set(key, value, { stop = false } = {}) {
    if (stop) stopRun();
    settings[key] = value;
    saveSettings();
  }
  // Kokoro ids start with af_/am_: the UI adds the voice's gender, translated.
  const gender = (id) => (id.startsWith("af_") ? t("voices.female") : id.startsWith("am_") ? t("voices.male") : "");
  const voiceOptions = $derived(st ? Object.entries(st.engines).flatMap(([eng, info]) =>
    Object.entries(info.voices).map(([id, name]) => ({
      value: `${eng}:${id}`,
      label: gender(id) ? `${name} (${gender(id)})` : name,
      group: eng === "kokoro" ? t("voices.kokoro") : info.label,
    }))) : []);

  function setVoice(v) {
    stopRun();
    [settings.engine, settings.voice] = v.split(":");
    saveSettings();
  }
  function setClone(on) {
    if (on && !st.voice_profile) { app.dialog = "voice"; return; }
    set("clone", on, { stop: true });
    clearAudioCache();
  }
</script>

<Modal open={app.dialog === "settings"} onclose={() => (app.dialog = null)} label={t("settings.title")}>
  <form method="dialog" class="dlg">
    <h2>{t("settings.title")}</h2>

    <div class="field-row">
      <span>{t("common.language")}</span>
      <div class="wide"><LanguageSelect width="100%" /></div>
    </div>

    <h3>{t("modes.repeat.label")}</h3>
    <div class="field-row">
      <span>{t("settings.passScore")}</span>
      <Slider label={t("settings.passScoreLabel")} min={40} max={95} step={5} value={settings.passScore}
        valuetext={t("settings.outOf", { n: settings.passScore })} onchange={(v) => set("passScore", v)} />
      <output class="tnum">{settings.passScore}/100</output>
    </div>
    <p class="note">{t("settings.passNote")}</p>

    <h3>{t("modes.follow.label")}</h3>
    <div class="field-row">
      <span>{t("settings.lead")}</span>
      <Slider label={t("settings.lead")} min={1} max={4} step={1} value={settings.lead}
        valuetext={t("reader.words", { count: settings.lead })} onchange={(v) => set("lead", v, { stop: true })} />
      <output class="tnum">{t("reader.words", { count: settings.lead })}</output>
    </div>
    <Toggle checked={settings.guideVoice} onchange={(v) => set("guideVoice", v, { stop: true })}>
      {t("settings.guideVoice")} <span class="muted">{t("settings.guideVoiceHint")}</span>
    </Toggle>
    <div class="row">
      <span class="note">{t("settings.learned", { state: settings.followSpu ? t("settings.learnedYes") : t("settings.learnedNo") })}</span>
      <button class="link" type="button" disabled={!settings.followSpu} onclick={() => set("followSpu", null, { stop: true })}>{t("settings.relearn")}</button>
    </div>

    <h3>{t("settings.refVoice")}</h3>
    {#if st}
      <div class="field-row">
        <span>{t("settings.voice")}</span>
        <div class="wide"><Select label={t("settings.voice")} value={voiceValue} disabled={autoVoice} width="100%" options={voiceOptions} onchange={setVoice} /></div>
      </div>
      {#if autoVoice}<p class="note">{t("settings.autoVoiceNote")}</p>{/if}
      {#if st.clone_available}
        <Toggle checked={settings.clone} onchange={setClone}>{t("settings.withMyVoice")} <span class="muted">{t("settings.withMyVoiceHint")}</span></Toggle>
      {/if}
    {/if}
    <Toggle checked={settings.auto} onchange={(v) => set("auto", v)}>
      {t("settings.autoAdvance")} <span class="muted">{t("settings.autoAdvanceHint")}</span>
    </Toggle>

    <div class="row"><span class="spacer"></span><button class="btn primary" value="close">{t("common.done")}</button></div>
  </form>
</Modal>

<style>
  h3 { margin: 8px 0 0; font-size: 13px; font-weight: 600; color: var(--muted); }
  .field-row { display: grid; grid-template-columns: 150px minmax(0, 1fr) auto; gap: 12px; align-items: center; min-height: 44px; }
  .field-row .wide { grid-column: 2 / span 2; min-width: 0; }
  output { min-width: 5.5em; text-align: right; }
  @media (max-width: 560px) { .field-row { grid-template-columns: 1fr auto; } .field-row span { grid-column: 1 / -1; } .field-row .wide { grid-column: 1 / -1; } }
</style>
