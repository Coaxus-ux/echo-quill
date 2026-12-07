// `cn` for the Svelte Animations components (src/components/animations):
// joins class names and lets later Tailwind classes override earlier ones.
import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export const cn = (...inputs) => twMerge(clsx(inputs));
