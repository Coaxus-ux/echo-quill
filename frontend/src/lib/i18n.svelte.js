// UI translations. `t(key, params)` reads the reactive locale, so anything
// rendered with it updates when the language changes.
import en from "../locales/en.js";
import es from "../locales/es.js";
import pt from "../locales/pt.js";
import fr from "../locales/fr.js";
import de from "../locales/de.js";
import it from "../locales/it.js";

export const LOCALES = [
  { code: "en", name: "English" },
  { code: "es", name: "Español" },
  { code: "pt", name: "Português" },
  { code: "fr", name: "Français" },
  { code: "de", name: "Deutsch" },
  { code: "it", name: "Italiano" },
];
const DICTS = { en, es, pt, fr, de, it };

function detect() {
  const saved = localStorage.getItem("ph-locale");
  if (saved in DICTS) return saved;
  for (const tag of navigator.languages ?? [navigator.language]) {
    const base = tag?.slice(0, 2).toLowerCase();
    if (base in DICTS) return base;
  }
  return "en";
}

export const i18n = $state({ locale: detect() });
document.documentElement.lang = i18n.locale;

export function setLocale(code) {
  if (!(code in DICTS)) return;
  i18n.locale = code;
  localStorage.setItem("ph-locale", code);
  document.documentElement.lang = code;
}

const lookup = (dict, key) => key.split(".").reduce((o, k) => (o == null ? o : o[k]), dict);

export function t(key, params = {}) {
  let v = lookup(DICTS[i18n.locale], key) ?? lookup(en, key);
  if (v == null) return key;
  if (typeof v === "object") v = v[new Intl.PluralRules(i18n.locale).select(params.count ?? 0)] ?? v.other;
  return v.replace(/\{(\w+)\}/g, (m, k) => (k in params ? String(params[k]) : m));
}

/** A number in the current locale, with a fixed number of decimals. */
export const num = (n, digits = 0) =>
  new Intl.NumberFormat(i18n.locale, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(n);

/** An error as text: translated when it carries a key (from the server or the app). */
export const errText = (e) => (e?.key ? t(e.key, e.params) : e?.message ?? String(e));

/** An Error that the UI shows translated. */
export class AppError extends Error {
  constructor(key, params = {}) {
    super(t(key, params));
    this.key = key;
    this.params = params;
  }
}
