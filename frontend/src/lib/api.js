export async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  if (!r.ok) {
    // The server sends { code, message, params }: the UI translates `code`
    // (errors.<code>) and falls back to the English message.
    let detail = r.statusText;
    try { detail = (await r.json()).detail || detail; } catch {}
    const e = new Error(typeof detail === "string" ? detail : detail.message);
    if (detail?.code) {
      e.key = `errors.${detail.code}`;
      e.params = detail.params ?? {};
    }
    e.status = r.status;
    throw e;
  }
  return r;
}

export const getJson = async (path, opts) => (await api(path, opts)).json();

export const postWav = (path, wav, signal) =>
  getJson(path, { method: "POST", body: wav, headers: { "Content-Type": "audio/wav" }, signal });

export class Aborted extends Error {
  constructor() { super("aborted"); this.name = "AbortError"; }
}

export const sleep = (ms, sig) => new Promise((res, rej) => {
  const t = setTimeout(res, ms);
  sig?.addEventListener("abort", () => { clearTimeout(t); rej(new Aborted()); }, { once: true });
});
