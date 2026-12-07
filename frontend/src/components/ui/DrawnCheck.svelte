<script>
  // A self-drawing mark: check (ok), cross (missing) or dash (optional, not installed).
  // The stroke draw follows Svelte Animations' animated-checkbox.
  import { motion } from "motion-sv";

  let { state = "ok", size = 22 } = $props();
  const PATHS = { ok: "M5 12.5 10 17 19 7", missing: "M7 7l10 10M17 7 7 17", optional: "M7 12h10" };
</script>

<span class="mark {state}" style:width="{size}px" style:height="{size}px" aria-hidden="true">
  <svg viewBox="0 0 24 24" width={size * 0.7} height={size * 0.7}>
    {#key state}
      <motion.path d={PATHS[state]} fill="transparent" stroke="currentColor" stroke-width={2.4}
        stroke-linecap="round" stroke-linejoin="round"
        initial={{ pathLength: 0, opacity: 0 }} animate={{ pathLength: 1, opacity: 1 }}
        transition={{ pathLength: { duration: 0.45, ease: "easeOut" }, opacity: { duration: 0.1 } }} />
    {/key}
  </svg>
</span>

<style>
  .mark { flex: none; display: inline-grid; place-items: center; border-radius: 50%; }
  .ok { background: color-mix(in srgb, var(--good) 16%, transparent); color: var(--good); }
  .missing { background: color-mix(in srgb, var(--bad) 14%, transparent); color: var(--bad); }
  .optional { background: color-mix(in srgb, var(--ink) 8%, transparent); color: var(--muted); }
</style>
