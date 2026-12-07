<script>
  // The UI language, saved in localStorage (ph-locale).
  import { i18n, LOCALES, setLocale, t } from "../../lib/i18n.svelte.js";
  import Select from "./Select.svelte";

  let { width = "150px" } = $props();
</script>

<Select label={t("common.language")} value={i18n.locale} {width} onchange={setLocale}
  options={LOCALES.map((l) => ({ value: l.code, label: l.name }))} />
