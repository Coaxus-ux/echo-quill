# Animation components

Copied from [Svelte Animations](https://sv-animations.vercel.app) (MIT, see
`LICENSE`), through its registry:

| File | Source |
|---|---|
| `blur-fade.svelte` | Magic UI · Blur Fade |
| `text-animate.svelte` | Magic UI · Text Animate |
| `border-beam.svelte` | Magic UI · Border Beam |
| `bar-spinner.svelte` | Spell UI · Bar Spinner |

The only change is the `cn` import path (`../../lib/utils.js`). They need
Tailwind (theme and utilities only, see `src/app.css`), `motion-sv`, `runed`,
`clsx` and `tailwind-merge`.
