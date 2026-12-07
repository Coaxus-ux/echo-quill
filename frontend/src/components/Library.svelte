<script>
  import { app } from "../lib/store.svelte.js";
  import { api } from "../lib/api.js";
  import { loadLibrary, openBook, uploadBook } from "../lib/engine.svelte.js";
  import { t, errText } from "../lib/i18n.svelte.js";
  import LanguageSelect from "./ui/LanguageSelect.svelte";

  let status = $state({ text: "", err: false });
  let over = $state(false);
  let removing = $state(null); // book id waiting for "yes, remove"

  const lastId = localStorage.getItem("ph-last-book");
  const last = $derived(app.books.find((b) => b.id === lastId));
  const others = $derived(app.books.filter((b) => b.id !== last?.id));
  const posOf = (id) => {
    try { return JSON.parse(localStorage.getItem(`ph-pos-${id}`) || "null"); } catch { return null; }
  };

  async function upload(file) {
    if (!file) return;
    status = { text: t("library.reading", { name: file.name }), err: false };
    try {
      const b = await uploadBook(file);
      status = { text: "", err: false };
      openBook(b.id);
    } catch (e) {
      status = { text: errText(e), err: true };
    }
  }

  async function remove(b) {
    removing = null;
    await api(`/api/books/${b.id}`, { method: "DELETE" });
    loadLibrary();
  }
</script>

<header class="bar">
  <span class="brand">Pron Helper</span>
  <span class="spacer"></span>
  <button class="link" type="button" onclick={() => (app.guide = true)}>{t("library.guide")}</button>
  <LanguageSelect />
  <button class="btn" type="button" onclick={() => (app.dialog = "voice")}>
    {app.status?.voice_profile ? t("library.myVoiceSaved") : t("library.myVoice")}
  </button>
</header>

<main class="lib">
  <div class="intro">
    <h1>{t("library.title")}</h1>
    <p class="muted">{t("library.intro")}</p>
  </div>

  {#if last}
    {@const pos = posOf(last.id)}
    <button class="continue" type="button" onclick={() => openBook(last.id)}>
      <span class="muted small">{t("library.keepReading")}</span>
      <span class="go">{t("library.continue")}</span>
      <span class="t">{last.title}</span>
      <span class="muted">{last.author || t("common.unknownAuthor")}{pos ? ` · ${t("library.position", { ch: pos.ch + 1, idx: pos.idx + 1 })}` : ""}</span>
    </button>
  {/if}

  {#if others.length}
    <ul class="books">
      {#each others as b (b.id)}
        <li>
          <button class="open" type="button" onclick={() => openBook(b.id)}>
            <span class="t">{b.title}</span>
            <span class="muted small">{b.author || t("common.unknownAuthor")} · {t("library.sections", { count: b.chapters })}</span>
          </button>
          {#if removing === b.id}
            <span class="ask" role="group" aria-label={t("library.removeAsk", { title: b.title })}>
              <span class="muted small">{t("library.removeQ")}</span>
              <button class="btn quiet" type="button" onclick={() => remove(b)}>{t("library.removeYes")}</button>
              <button class="link" type="button" onclick={() => (removing = null)}>{t("common.no")}</button>
            </span>
          {:else}
            <button class="link" type="button" onclick={() => (removing = b.id)}>{t("library.remove")}</button>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}

  <label class="drop" class:over
    ondragover={(e) => { e.preventDefault(); over = true; }}
    ondragleave={() => (over = false)}
    ondrop={(e) => { e.preventDefault(); over = false; upload(e.dataTransfer.files[0]); }}>
    <input type="file" accept=".epub,application/epub+zip" onchange={(e) => upload(e.target.files[0])} />
    <strong>{t("library.uploadTitle")}</strong>
    <span class="muted">{t("library.uploadHint")}</span>
  </label>
  <p class="status" class:err={status.err} role="status">{status.text}</p>
  {#if !app.books.length && !status.text}
    <p class="muted">{t("library.empty")}</p>
  {/if}
</main>

<style>
  .bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; padding: 12px 28px; border-bottom: 1px solid var(--line); }
  .brand { font-family: var(--serif); font-weight: 600; font-size: 18px; }
  .lib { max-width: 880px; margin: 0 auto; padding: 48px 24px; display: flex; flex-direction: column; gap: 28px; }
  .intro { display: flex; flex-wrap: wrap; gap: 12px 24px; align-items: end; justify-content: space-between; }
  h1 { margin: 0; font-family: var(--serif); font-weight: 600; font-size: 40px; }
  .intro p { margin: 0; max-width: 380px; line-height: 1.5; }
  .small { font-size: 13px; }
  .continue {
    display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 6px 24px; align-items: center; text-align: left;
    padding: 28px; background: var(--panel); border: 1px solid var(--line); border-radius: 12px; cursor: pointer;
  }
  .continue:hover { border-color: var(--muted); }
  .continue .go {
    grid-column: 2; grid-row: 1 / span 3; display: inline-flex; align-items: center; min-height: 48px; padding: 0 22px;
    background: var(--btn); color: var(--btn-ink); border-radius: 24px; font-weight: 600;
  }
  .continue .t { font-family: var(--serif); font-size: 26px; }
  .books { list-style: none; margin: 0; padding: 0; }
  .books li { display: flex; align-items: center; gap: 16px; padding: 14px 0; border-bottom: 1px solid var(--line); }
  .open { flex: 1; display: flex; flex-direction: column; gap: 2px; text-align: left; border: none; background: none; padding: 4px 0; cursor: pointer; }
  .open .t { font-family: var(--serif); font-size: 19px; }
  .ask { display: flex; align-items: center; gap: 8px; }
  .drop { display: flex; flex-direction: column; gap: 6px; padding: 32px; border: 1.5px dashed var(--line); border-radius: 12px; cursor: pointer; position: relative; }
  .drop.over { border-color: var(--ink); }
  .drop:focus-within { outline: 2px solid var(--focus); outline-offset: 2px; }
  .drop input { position: absolute; opacity: 0; width: 1px; height: 1px; }
  .status { margin: -12px 0 0; min-height: 1.4em; color: var(--muted); }
  .status.err { color: var(--bad); }
  @media (max-width: 560px) {
    .bar { padding: 10px 16px; }
    .continue { grid-template-columns: 1fr; }
    .continue .go { grid-column: 1; grid-row: auto; justify-self: start; margin-top: 8px; }
  }
</style>
