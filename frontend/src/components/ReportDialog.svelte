<script>
  import { app } from "../lib/store.svelte.js";
  import { getJson } from "../lib/api.js";
  import { playUrl, newSession } from "../lib/engine.svelte.js";
  import { band } from "../lib/text.js";
  import Modal from "./Modal.svelte";
  import { t, errText } from "../lib/i18n.svelte.js";

  let rep = $state(null);
  let err = $state("");

  $effect(() => {
    if (app.dialog !== "report") return;
    rep = null;
    err = "";
    getJson(`/api/report/${app.book.id}?session=${app.session}`).then((r) => (rep = r), (e) => (err = errText(e)));
  });

  const big = $derived(rep?.count ? [
    [rep.score, t("scores.total")], [rep.pronunciation, t("scores.sounds")], [rep.intonation, t("scores.intonation")],
    [rep.rhythm, t("scores.rhythm")], [rep.count, t("report.sentences")],
  ] : []);

  function startNew() { newSession(); app.dialog = null; }
</script>

<Modal open={app.dialog === "report"} onclose={() => (app.dialog = null)} label={t("report.title")}>
  <form method="dialog" class="dlg wide">
    <h2>{t("report.title")}</h2>
    {#if err}
      <p class="err">{err}</p>
    {:else if !rep}
      <p class="muted">{t("report.loading")}</p>
    {:else if !rep.count}
      <p class="muted">{t("report.empty")}</p>
    {:else}
      <div class="scores">
        {#each big as [v, label]}
          <div><b class="tnum">{v == null ? "–" : Math.round(v)}</b><span class="muted">{label}</span></div>
        {/each}
      </div>
      <h3>{t("report.worstFirst")}</h3>
      <div class="table-wrap">
        <table>
          <thead><tr><th>{t("report.sentence")}</th><th class="num">{t("report.score")}</th><th><span class="sr">{t("report.listen")}</span></th></tr></thead>
          <tbody>
            {#each rep.sentences.slice(0, 20) as s}
              <tr>
                <td>{s.text}</td>
                {#if s.reliable === false}
                  <td class="num muted" title={t("report.notCounted")}><span aria-hidden="true">–</span><span class="sr">{t("report.notCounted")}</span></td>
                {:else}
                  <td class="num score-{band(s.score)}">{Math.round(s.score)}</td>
                {/if}
                <td><button class="btn quiet" type="button" onclick={() => playUrl(`/api/recordings/${s.recording}`).catch(() => {})}>{t("actions.hearMe")}</button></td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
      <p class="note">
        {rep.ref_modes.some((m) => m !== "plain") ? t("report.noteClone") : t("report.notePlain")}
      </p>
    {/if}
    <div class="row">
      <button type="button" class="btn" onclick={startNew}>{t("report.newSession")}</button>
      <span class="spacer"></span>
      <button class="btn primary" value="close">{t("report.keepReading")}</button>
    </div>
  </form>
</Modal>

<style>
  .wide { width: min(780px, 94vw); }
  .scores { display: flex; gap: 28px; flex-wrap: wrap; }
  .scores div { display: flex; flex-direction: column; }
  .scores b { font-family: var(--serif); font-size: 32px; font-weight: 500; }
  .scores span { font-size: 13px; }
  h3 { margin: 6px 0 0; font-size: 15px; }
  .table-wrap { overflow-x: auto; max-height: 50vh; }
  table { width: 100%; border-collapse: collapse; font-size: 14px; }
  th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--line); vertical-align: middle; }
  td:first-child { font-family: var(--serif); font-size: 15px; }
  th { color: var(--muted); font-weight: 500; }
  .num { text-align: right; font-weight: 600; font-variant-numeric: tabular-nums; }
  .sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
</style>
