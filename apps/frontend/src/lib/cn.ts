/**
 * Reusable UI primitives for the Digital Chancellor design system.
 * Follows: no 1px borders for sectioning, tonal layering, ghost borders for accessibility only.
 */

import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: Parameters<typeof clsx>): string {
  return twMerge(clsx(...inputs));
}
