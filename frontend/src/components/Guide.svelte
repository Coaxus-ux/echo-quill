<script>
  // The getting-started walkthrough, shown on first run and from the library header.
  // Animations come from Svelte Animations (components/animations) and respect prefers-reduced-motion.
  import { tick } from "svelte";
  import { MotionConfig } from "motion-sv";
  import { app, settings, saveSettings, MODES } from "../lib/store.svelte.js";
  import { getJson } from "../lib/api.js";
  import { openBook, uploadBook } from "../lib/engine.svelte.js";
  import { i18n, t, errText } from "../lib/i18n.svelte.js";
  import LanguageSelect from "./ui/LanguageSelect.svelte";
  import DrawnCheck from "./ui/DrawnCheck.svelte";
  import BlurFade from "./animations/blur-fade.svelte";
  import TextAnimate from "./animations/text-animate.svelte";
  import BorderBeam from "./animations/border-beam.svelte";
  import BarSpinner from "./animations/bar-spinner.svelte";

  const STEPS = ["welcome", "setup", "voice", "book", "mode"];
  let step = $state(0);
  let heading = $state();

  async function go(k) {
    step = Math.max(0, Math.min(STEPS.length - 1, k));
    await tick();
    heading?.focus({ preventScroll: true });
  }

  function close(bookId = null) {
    localStorage.setItem("ph-guide-done", "1");
    app.guide = false;
    if (bookId) openBook(bookId);
  }
  const finish = () => close(added?.id ?? app.books[0]?.id ?? null);

  // Commands to run from the project folder; the same as docs/GETTING-STARTED.md.
  const KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0";
  const OPENVOICE_URL = "https://huggingface.co/myshell-ai/OpenVoiceV2/resolve/main/converter";
  const PARTS = [
    {
      id: "kokoro", required: true,
      cmd: `mkdir -p models/kokoro
curl -L -o models/kokoro/kokoro-v1.0.onnx ${KOKORO_URL}/kokoro-v1.0.onnx
curl -L -o models/kokoro/voices-v1.0.bin ${KOKORO_URL}/voices-v1.0.bin`,
    },
    {
      id: "openvoice", required: true,
      cmd: `git clone https://github.com/myshell-ai/OpenVoice.git vendor/OpenVoice
git -C vendor/OpenVoice checkout 74a1d147b17a8c3092dd5430504bd83ef6c7eb23
mkdir -p models/openvoice/converter
curl -L -o models/openvoice/converter/checkpoint.pth ${OPENVOICE_URL}/checkpoint.pth
curl -L -o models/openvoice/converter/config.json ${OPENVOICE_URL}/config.json`,
    },
    {
      id: "seedvc", required: false,
      cmd: `git clone https://github.com/Plachtaa/seed-vc.git vendor/seed-vc
git -C vendor/seed-vc checkout 51383efd921027683c89e5348211d93ff12ac2a8
git -C vendor/seed-vc apply "$PWD/patches/seed-vc-bigvgan.patch"
mkdir -p models/seed-vc && ln -s ../../models/seed-vc vendor/seed-vc/checkpoints
.venv/bin/python -c "from server import tts; tts.seedvc_model(); print(list(tts.cloners()))"`,
    },
    { id: "openai", required: false, cmd: "cp .env.example .env   # then set OPENAI_API_KEY in .env" },
  ];

  let checking = $state(false);
  let checkErr = $state("");
  let copied = $state(null);
  const setup = $derived(app.status?.setup ?? null);
  const missingRequired = $derived(setup ? PARTS.some((p) => p.required && !setup[p.id]) : false);

  async function recheck() {
    checking = true;
    checkErr = "";
    try {
      // A short minimum, so the spinner reads as "checked" rather than a flicker.
      const [status] = await Promise.all([getJson("/api/status"), new Promise((r) => setTimeout(r, 450))]);
      app.status = status;
    } catch (e) {
      checkErr = errText(e);
    } finally {
      checking = false;
    }
  }
  $effect(() => { if (STEPS[step] === "setup") recheck(); });

  async function copy(p) {
    try {
      await navigator.clipboard.writeText(p.cmd);
      copied = p.id;
      setTimeout(() => copied === p.id && (copied = null), 1600);
    } catch {}
  }

  const voiceSaved = $derived(!!app.status?.voice_profile);
  const canClone = $derived(!!app.status?.clone_available);

  let uploading = $state(false);
  let added = $state(null);
  let bookErr = $state("");
  async function upload(file) {
    if (!file) return;
    uploading = true;
    bookErr = "";
    try {
      added = await uploadBook(file);
    } catch (e) {
      bookErr = errText(e);
    } finally {
      uploading = false;
    }
  }

  function pickMode(id) {
    settings.mode = id;
    saveSettings();
  }

  const animKey = $derived(`${step}-${i18n.locale}`);
</script>

<MotionConfig reducedMotion="user">
<div class="guide">
  <header class="bar">
    <span class="brand">Pron Helper</span>
    <span class="muted small tnum">{t("guide.stepOf", { n: step + 1, total: STEPS.length })}</span>
    <span class="spacer"></span>
    <LanguageSelect />
    <button class="link" type="button" onclick={() => close()}>{t("guide.skip")}</button>
  </header>

  <div class="progress" aria-hidden="true">
    {#each STEPS as _, k}<i class:on={k <= step}></i>{/each}
  </div>

  <main class="body" aria-label={t("guide.label")}>
    {#key animKey}
      <h1 bind:this={heading} tabindex="-1">
        <TextAnimate content={t(`guide.${STEPS[step]}.title`)} animation="blurInUp" by="word" startOnView={false} once accessible={false} />
      </h1>
    {/key}

    {#key step}
      <BlurFade delay={0.12} triggerOnView={false}>
        {#if STEPS[step] === "welcome"}
          <p class="lead">{t("guide.welcome.body")}</p>
          <ol class="points">
            {#each ["p1", "p2", "p3"] as p, k}
              <li>
                <BlurFade delay={0.3 + k * 0.12} triggerOnView={false}>
                  <span class="num tnum">{k + 1}</span><span>{t(`guide.welcome.${p}`)}</span>
                </BlurFade>
              </li>
            {/each}
          </ol>

        {:else if STEPS[step] === "setup"}
          <p class="lead">{t("guide.setup.body")}</p>
          {#if !setup && checking}
            <p class="row muted"><BarSpinner size={18} /> {t("guide.setup.checking")}</p>
          {:else if setup}
            <ul class="parts">
              {#each PARTS as p, k (p.id)}
                {@const ok = setup[p.id]}
                <li class="part">
                  <BlurFade delay={k * 0.08} triggerOnView={false}>
                    <div class="part-head">
                      {#if checking}<span class="spin"><BarSpinner size={16} /></span>
                      {:else}<DrawnCheck state={ok ? "ok" : p.required ? "missing" : "optional"} />{/if}
                      <div class="part-text">
                        <span class="part-name">{t(`guide.setup.${p.id}.name`)}
                          <span class="tag">{p.required ? t("guide.setup.required") : t("guide.setup.optional")}</span></span>
                        <span class="muted small" class:err={!ok && p.required}>{t(`guide.setup.${p.id}.${ok ? "ok" : "missing"}`)}</span>
                      </div>
                    </div>
                    {#if !ok}
                      <details>
                        <summary>{t("guide.setup.howTo")}</summary>
                        <p class="muted small">{t("guide.setup.runIn")}</p>
                        <div class="cmd">
                          <pre>{p.cmd}</pre>
                          <button class="btn quiet copy" type="button" onclick={() => copy(p)}>
                            {copied === p.id ? t("common.copied") : t("common.copy")}
                          </button>
                        </div>
                      </details>
                    {/if}
                  </BlurFade>
                </li>
              {/each}
            </ul>
            <p class="summary" class:err={missingRequired} role="status">
              {missingRequired ? t("guide.setup.missingRequired") : t("guide.setup.allGood")}
            </p>
          {/if}
          {#if checkErr}<p class="err">{checkErr}</p>{/if}
          <div class="row">
            <button class="btn" type="button" disabled={checking} onclick={recheck}>{t("guide.setup.recheck")}</button>
          </div>

        {:else if STEPS[step] === "voice"}
          <p class="lead">{t("guide.voice.body")}</p>
          <ul class="tips">
            {#each ["tip1", "tip2", "tip3"] as tip}<li>{t(`guide.voice.${tip}`)}</li>{/each}
          </ul>
          <p class="note">{t("guide.voice.note")}</p>
          <div class="card">
            {#if voiceSaved}
              <p class="row done"><DrawnCheck state="ok" /> {t("guide.voice.done")}</p>
              <div><button class="btn" type="button" onclick={() => (app.dialog = "voice")}>{t("guide.voice.rerecord")}</button></div>
            {:else if canClone}
              <BorderBeam size={90} duration={7} colorFrom="var(--hi)" colorTo="var(--mid)" borderWidth={2} />
              <div><button class="btn primary" type="button" onclick={() => (app.dialog = "voice")}>{t("guide.voice.record")}</button></div>
            {:else}
              <p class="row"><DrawnCheck state="optional" /> <span class="muted">{t("guide.voice.unavailable")}</span></p>
            {/if}
            <p class="note">{t("guide.voice.privacy")}</p>
          </div>

        {:else if STEPS[step] === "book"}
          <p class="lead">{t("guide.book.body")}</p>
          <div class="card">
            {#if !added && !app.books.length}
              <BorderBeam size={90} duration={7} colorFrom="var(--hi)" colorTo="var(--mid)" borderWidth={2} />
            {/if}
            {#if added}
              <p class="row done"><DrawnCheck state="ok" /> {t("guide.book.added", { title: added.title })}</p>
            {:else if app.books.length}
              <p class="row done"><DrawnCheck state="ok" /> {t("guide.book.have", { count: app.books.length })}</p>
            {/if}
            <div class="row">
              <label class="btn" class:primary={!added && !app.books.length} aria-disabled={uploading}>
                <input type="file" accept=".epub,application/epub+zip" disabled={uploading}
                  onchange={(e) => upload(e.target.files[0])} />
                {#if uploading}<BarSpinner size={16} />{/if}
                {t("guide.book.upload")}
              </label>
            </div>
            {#if bookErr}<p class="err" role="alert">{bookErr}</p>{/if}
          </div>

        {:else if STEPS[step] === "mode"}
          <p class="lead">{t("guide.mode.body")}</p>
          <div class="modes" role="radiogroup" aria-label={t("player.mode")}>
            {#each MODES as id, k (id)}
              <BlurFade delay={k * 0.06} triggerOnView={false}>
                <button type="button" class="mode" role="radio" aria-checked={settings.mode === id} onclick={() => pickMode(id)}>
                  {#if settings.mode === id}
                    <BorderBeam size={70} duration={6} colorFrom="var(--hi)" colorTo="var(--mid)" borderWidth={2} />
                  {/if}
                  <span class="mode-name">{t(`modes.${id}.label`)}
                    {#if id === "repeat"}<span class="tag">{t("guide.mode.recommended")}</span>{/if}</span>
                  <span class="muted small">{t(`modes.${id}.desc`)}</span>
                </button>
              </BlurFade>
            {/each}
          </div>
        {/if}
      </BlurFade>
    {/key}
  </main>

  <footer class="nav">
    <button class="btn" type="button" disabled={step === 0} onclick={() => go(step - 1)}>{t("common.back")}</button>
    <span class="spacer"></span>
    {#if step < STEPS.length - 1}
      <button class="btn primary" type="button" onclick={() => go(step + 1)}>{t("common.next")}</button>
    {:else}
      <button class="btn primary" type="button" onclick={finish}>{t("guide.finish")}</button>
    {/if}
  </footer>
</div>
</MotionConfig>

<style>
  .guide { min-height: 100vh; min-height: 100dvh; display: flex; flex-direction: column; }
  .bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; padding: 12px 28px; border-bottom: 1px solid var(--line); }
  .brand { font-family: var(--serif); font-weight: 600; font-size: 18px; }
  .small { font-size: 13px; }

  .progress { display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; padding: 0 28px; margin-top: 16px; }
  .progress i { height: 4px; border-radius: 2px; background: var(--line); position: relative; overflow: hidden; }
  .progress i::after {
    content: ""; position: absolute; inset: 0; background: var(--ink);
    transform: scaleX(0); transform-origin: left; transition: transform .45s ease-out;
  }
  .progress i.on::after { transform: scaleX(1); }

  .body { flex: 1; width: 100%; max-width: 760px; margin: 0 auto; padding: 40px 24px 24px; display: flex; flex-direction: column; gap: 20px; }
  h1 { margin: 0; font-family: var(--serif); font-weight: 600; font-size: 36px; line-height: 1.2; outline: none; }
  /* TextAnimate's container keeps template whitespace (pre-wrap); the words carry their own spaces. */
  h1 :global(.whitespace-pre-wrap) { white-space: normal; }
  .lead { margin: 0 0 18px; font-size: 17px; line-height: 1.55; max-width: 62ch; }

  .points { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 12px; }
  .points li :global(div > div) { display: flex; align-items: center; gap: 14px; font-size: 17px; }
  .num {
    flex: none; width: 34px; height: 34px; border-radius: 50%; display: grid; place-items: center;
    background: var(--hi); color: var(--ink); font-weight: 600;
  }

  .parts { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 10px; }
  .part { background: var(--panel); border: 1px solid var(--line); border-radius: 12px; padding: 14px 16px; }
  .part-head { display: flex; align-items: center; gap: 14px; }
  .part-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
  .part-name { font-weight: 600; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
  .spin { width: 22px; display: grid; place-items: center; color: var(--muted); }
  .tag {
    font-size: 11px; font-weight: 600; letter-spacing: .02em; text-transform: uppercase; color: var(--muted);
    border: 1px solid var(--line); border-radius: 999px; padding: 1px 8px;
  }
  details { margin: 12px 0 0 36px; }
  summary { cursor: pointer; color: var(--muted); min-height: 32px; display: list-item; }
  .cmd { position: relative; margin-top: 6px; }
  pre {
    margin: 0; padding: 12px 14px; padding-right: 88px; background: var(--paper); border: 1px solid var(--line); border-radius: 8px;
    font: 12.5px/1.6 ui-monospace, "SF Mono", Menlo, monospace; white-space: pre-wrap; word-break: break-all;
  }
  .copy { position: absolute; top: 6px; right: 6px; min-height: 32px; padding: 0 10px; font-size: 13px; }
  .summary { margin: 4px 0 0; font-weight: 600; color: var(--good); }
  .summary.err { color: var(--bad); }

  .tips { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 4px; }
  .card {
    position: relative; margin-top: 8px; padding: 20px; border: 1px solid var(--line); border-radius: 12px; background: var(--panel);
    display: flex; flex-direction: column; gap: 12px;
  }
  .card p { margin: 0; }
  .done { font-weight: 600; }
  .card label input { position: absolute; opacity: 0; width: 1px; height: 1px; }
  .card label:focus-within { outline: 2px solid var(--focus); outline-offset: 2px; }
  .card label[aria-disabled="true"] { opacity: .6; pointer-events: none; }

  .modes { display: flex; flex-direction: column; gap: 10px; }
  .mode {
    position: relative; width: 100%; display: flex; flex-direction: column; gap: 4px; text-align: left; cursor: pointer;
    padding: 14px 16px; background: var(--panel); border: 1px solid var(--line); border-radius: 12px;
  }
  .mode:hover { border-color: var(--muted); }
  .mode[aria-checked="true"] { border-color: var(--ink); }
  .mode-name { font-weight: 600; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }

  .nav {
    position: sticky; bottom: 0; display: flex; gap: 12px; padding: 12px 28px;
    border-top: 1px solid var(--line); background: var(--panel);
  }
  .nav .btn { min-width: 120px; }

  @media (max-width: 560px) {
    .bar, .nav { padding-left: 16px; padding-right: 16px; }
    .progress { padding: 0 16px; }
    .body { padding-top: 28px; }
    h1 { font-size: 28px; }
    details { margin-left: 0; }
  }
</style>
