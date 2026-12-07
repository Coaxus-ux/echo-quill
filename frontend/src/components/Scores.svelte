<script>
  import { t } from "../lib/i18n.svelte.js";
  import { trusted } from "../lib/text.js";
  let { res } = $props();
  const shown = (v) => (trusted(res) ? v : null);
  const rows = $derived([
    [t("scores.sounds"), shown(res.pronunciation)], [t("scores.intonation"), shown(res.intonation)],
    [t("scores.rhythm"), shown(res.rhythm)],
  ]);
</script>

<dl class="subs">
  {#each rows as [label, v]}
    <dt>{label}</dt>
    <dd><span class="bar"><i style:width="{v ?? 0}%"></i></span></dd>
    <dd class="v">{v == null ? "–" : Math.round(v)}</dd>
  {/each}
</dl>
{#if res.quality && !res.quality.reliable}
  <p class="note" role="status">{t(`take.${res.quality.issue}`)}</p>
{/if}
