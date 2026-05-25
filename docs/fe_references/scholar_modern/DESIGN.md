# Design System: The Academic Authority

## 1. Overview & Creative North Star: "The Digital Chancellor"
This design system moves away from the "generic portal" aesthetic, embracing a philosophy of **Institutional Elegance**. Our Creative North Star is **The Digital Chancellor**: a persona that is authoritative yet accessible, traditional yet technologically advanced. 

We break the "template" look by rejecting rigid boxes and heavy borders. Instead, we utilize **intentional asymmetry**, where large serif headlines anchor the page, and content flows through a series of layered, tonal surfaces. The layout should feel like a high-end academic journal—spacious, intellectual, and meticulously curated. We prioritize "white space" as a functional element that promotes cognitive clarity and focus.

---

## 2. Colors: Tonal Depth & The "No-Line" Rule
The palette is rooted in the heritage of Deep Navy and Academic Gold, but its application is modern and ethereal.

*   **Primary & Sophistication:** We use `primary` (#003669) and `primary_container` (#134D8B) to establish trust.
*   **The Gold Standard:** `secondary` (#735c00) and its containers are used sparingly for "Moments of Excellence"—CTAs, badges, or high-level status indicators.
*   **The "No-Line" Rule:** To achieve a premium feel, **1px solid borders for sectioning are strictly prohibited.** Do not use lines to separate a sidebar from a main view or a header from a body. Boundaries must be defined solely through background color shifts. For example, a `surface_container_low` sidebar sitting against a `surface` background.
*   **The "Glass & Gradient" Rule:** Main CTAs or Hero sections should use a subtle linear gradient from `primary` to `primary_container` (at a 135-degree angle) to provide a "soul" and depth that flat color cannot provide. Floating navigation or modals should utilize **Glassmorphism**: a semi-transparent `surface_container_lowest` with a 12px-20px backdrop-blur.

---

## 3. Typography: Editorial Authority
We use a high-contrast pairing to distinguish between "The Narrative" (Headings) and "The Data" (Body).

*   **Display & Headlines (Noto Serif):** These are our "Voice of Authority." Use `display-lg` and `headline-md` with generous tracking and line-height. They should feel like the masthead of a prestigious university.
*   **Body & Labels (Inter/Montserrat):** Our workhorse. `body-md` is the standard for all reading. For academic data and dashboards, `label-md` provides the necessary density without sacrificing legibility.
*   **Hierarchy:** Always lead with a Serif headline to ground the page, followed by a Sans-Serif sub-headline in `on_surface_variant` to create a soft, multi-dimensional reading experience.

---

## 4. Elevation & Depth: Tonal Layering
Traditional shadows and structural lines are replaced by **The Layering Principle**. Depth is an evolution of color, not a drop-shadow.

*   **Surface Stacking:** 
    *   **Base:** `surface` (#f6f9ff)
    *   **Sectioning:** `surface_container_low` (#f0f4fa)
    *   **Interactive Cards:** `surface_container_lowest` (#ffffff)
    *   *Result:* A card appears to "lift" simply because it is whiter than the section beneath it.
*   **Ambient Shadows:** If a "floating" element (like a dropdown or modal) requires a shadow, it must be an **Ambient Glow**: `on_surface` color at 4% opacity, with a 32px blur and 8px Y-offset.
*   **The "Ghost Border" Fallback:** If a border is required for accessibility (e.g., in high-contrast modes), use a "Ghost Border": `outline_variant` at 15% opacity. Never use 100% opaque lines.

---

## 5. Components: Style & Implementation

### Forms & Input Fields
Inputs should feel integrated. Use `surface_container_high` as the field background with a `primary` bottom-indicator (2px) that expands on focus. 
*   **Do not use box-outlines.** 
*   Labels should use `label-md` in `on_surface_variant`, shifting to `primary` on focus.

### File Uploads (The "Vault" Style)
The upload zone should be a `surface_container_low` dashed area (using the Ghost Border rule). Upon drag-over, the background should transition to `primary_fixed` with a subtle glassmorphism overlay.

### Status Timelines (The "Academic Journey")
Avoid harsh lines. Use a 4px wide vertical track in `surface_container_highest`. Active states are marked by `secondary` (Gold) nodes. Completed states use `primary`. Labels should be offset to create an asymmetrical, editorial flow.

### Data Dashboards
*   **Cards:** Forbid divider lines. Separate content using `title-sm` headers and 24px-32px of vertical white space.
*   **Charts:** Use the `primary` to `primary_container` gradient for bar charts. Use `tertiary` (#73000b) only for critical "At Risk" data points.
*   **Chips:** Use `lg` roundedness (0.5rem). Filter chips should be `surface_container_high` with `on_surface` text; selected chips switch to `primary` with `on_primary` text.

### Buttons
*   **Primary:** Linear gradient (`primary` to `primary_container`), `xl` roundedness (0.75rem), `on_primary` text. 
*   **Secondary:** Ghost style—no background, only a `primary` label with a subtle `surface_container_high` hover state.

---

## 6. Do’s and Don’ts

### Do:
*   **Embrace Asymmetry:** Align a headline to the left but push the body content slightly right to create an "Editorial Grid."
*   **Use Subtle Transitions:** All hover states should have a 300ms ease-in-out transition.
*   **Prioritize Breathing Room:** If you think there is enough margin, add 8px more. The system relies on space to feel "Premium."

### Don't:
*   **Don't use 1px Dividers:** Use background color steps (`surface` → `surface_container_low`) to separate sections.
*   **Don't use Pure Black:** Use `on_background` (#171c21) for text to maintain a sophisticated, soft-ink look.
*   **Don't Over-round:** Stick to the `md` (0.375rem) or `lg` (0.5rem) roundedness for most components. Full rounding is only for tags or pill-buttons.