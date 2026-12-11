# OrderFit mobile financial decision experience: design specification

This document records the exact design implemented in `orderfit-ux-prototype.html`. Every value below matches the prototype's CSS (`:root` tokens and component rules). If the two ever disagree, fix the disagreement, don't guess.

- Light mode only. There is no dark theme.
- Primary viewport: 390 px wide. Supported range: 320–430 px.
- Read alongside `IMPLEMENTATION.md`, which covers behaviour, data binding and enforcement.

---

## 1. Design principles

1. Every screen answers at least one of: *Can I accept this order? What is the problem? What can I change? Will that change solve the problem? What should I do next?*
2. One prominent financial figure per assessment. Supporting figures live in **Financial details**.
3. Hierarchy comes from typography and whitespace, not from cards. Coloured surfaces are reserved for financial state.
4. There is one primary action per screen. Secondary actions are list rows or quiet buttons.
5. Never show a stale result. When inputs change, the result goes straight to the checking state.
6. Financial safety, business policy and approval permission are three separate signals, and each is shown separately.

---

## 2. Colour

### 2.1 Brand (placeholder: must be replaced)

No application screenshots came with the brief, and the existing codebase was out of bounds. So the exact OrderFit orange and font **could not be confirmed**. The prototype uses the placeholder values below. Production must map them to the existing OrderFit brand tokens. Do not ship these hex values as new brand colours if the app already defines its own.

| Token | Hex | Use | Contrast |
|---|---|---|---|
| `--brand` | `#F26A1B` | Slider fill, focus-ring tint | Decorative only, never text |
| `--brand-strong` | `#C4470A` | Primary button background, slider thumb border | 4.9 : 1 with white text |
| `--brand-pressed` | `#A93C08` | Primary button `:active` | 6.3 : 1 with white |
| `--brand-ink` | `#B23F08` | Orange text links, Ask OrderFit badge text | 5.8 : 1 on white |
| `--brand-tint` | `#FFF1E7` | Ask OrderFit badge, user chat bubble, "AI live" pill | — |
| `--brand-tint-border` | `#F6D3BA` | Border for the tint surfaces | — |

If the existing brand orange is lighter than `#C4470A`, keep a darker shade for button backgrounds and text so white-on-orange stays at or above 4.5 : 1.

### 2.2 Neutrals

| Token | Hex | Use |
|---|---|---|
| `--bg` | `#FAF8F5` | App background (warm off-white), header and footer background |
| `--surface` | `#FFFFFF` | Tiles, payment box, inputs, sheets, secondary buttons |
| `--surface-2` | `#F3F0EB` | Quiet neutral surface: policy note, chat context strip, pressed rows, "Your choice" tag |
| `--text` | `#1F1D1A` | Charcoal primary text |
| `--text-2` | `#57524B` | Secondary text and labels (7.7 : 1 on white) |
| `--text-3` | `#6F6961` | Meta text, chevrons (5.4 : 1 on white) |
| `--border` | `#E8E3DB` | Default 1 px borders and dividers |
| `--border-strong` | `#D5CEC3` | Secondary button and input borders, pct underline |
| `--disabled-bg` | `#E9E4DC` | Disabled primary button |
| `--disabled-text` | `#8A837A` | Disabled text |
| Slider track | `#E6E0D7` | Unfilled slider track, spinner ring |
| Body text on state surfaces | `#3D3A35` | Assessment copy and figure labels on green/orange/red surfaces |

### 2.3 Financial states

| State | Surface | Border | Ink (headings, labels) | Dot / chart |
|---|---|---|---|---|
| Safe | `#EAF5EE` | `#CDE5D5` | `#1D6A3D` | `#2F8F5B` |
| Adjustable (accept with changes) | `#FFF3E5` | `#F5DBBB` | `#8F4409` | `#E07B12` |
| Unsafe (risky) | `#FDEDEC` | `#F3CFCC` | `#A1292A` | `#D2433F` |

Use the adjustable orange only for financial state. It is visibly different from the brand orange: it's a softer, more yellow surface, and the text is brown, not orange.

### 2.4 Things to avoid (by design)

No dark or black cards, no gradients (except the slider fill), no glassmorphism, no decorative illustrations. The only shadow in the app is on the slider thumb. The desktop presentation viewport has a stage shadow, but that isn't part of the app.

---

## 3. Typography

**Font family (temporary fallback):**
`system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, "Noto Sans", "Noto Sans Bengali", "Nirmala UI", sans-serif`

Production must use the existing OrderFit font family. The trailing Bengali-capable fonts are there so the taka sign `৳` (U+09F3) renders. Make sure the production font (or its fallback) has this glyph.

All financial figures use `font-variant-numeric: tabular-nums`.

| Role | Size / line height | Weight | Letter spacing | Where |
|---|---|---|---|---|
| Hero figure | `clamp(32px, 9.4cqi, 40px)` / 1.1 | 700 | −0.02em | Assessment figure (A, B, C) |
| Percentage display | `clamp(52px, 15cqi, 60px)` / 1.05 | 750 | −0.03em | Upfront % input |
| Percentage sign | `clamp(30px, 8.5cqi, 34px)` | 700 | — | The "%" after the input |
| Review percentage | `clamp(40px, 12cqi, 48px)` / 1.05 | 750 | −0.02em | Review screen, "upfront" suffix 20 px / 600 |
| Home title | 28 / 34 | 700 | −0.01em | "Latest order verdicts" |
| Page title | 24 / 30 | 700 | −0.01em | Customer name (B), "Review payment plan", chat intro |
| Success title | 26 / 32 | 700 | — | "Order confirmed" |
| Assessment heading | 22 / 28 | 700 | −0.01em | "You're good to go." etc. |
| Section title | 20 / 26 | 650 | −0.005em | "Order summary", "Make it work" |
| Result title | 20 / 26 | 700 | — | "This plan works." |
| Order value (identity) | 20 / 26 | 700 | — | ৳3,00,000 in the order identity block |
| Payment value | 20 / 26 | 700 | — | Upfront / remaining amounts |
| Result figure | 28 / 34 | 700 | −0.01em | Amount in the result card |
| Tile value | 18 / 24 | 650 | — | Bento values, review key-value values |
| Header title | 17 / 22 | 600 | — | Header bar |
| Button | 17 / 1 | 600 | — | All buttons |
| Solve lead | 17 / 24 | 600 | — | "Get some money upfront" |
| Body | 16 / 24 | 400 | — | Paragraphs, assessment copy, chat |
| Row link label | 16 / 22 | 500 | — | Secondary action rows |
| Subhead | 16 / 22 | 600 | — | "Payments", no-solution heading |
| Label | 14 / 20 | 400–500 | — | Tile labels, figure labels (500) |
| Meta | 14 / 20 | 400 | — | Dates, percentages under amounts |
| Small | 13 / 16 | 600 | — | Slider markers, provenance pills, chart tag |

Minimum text size in the app is **13 px**, used only for slider markers, slider end labels, provenance pills and the chart tag. At widths of 340 px or less, tile and payment labels drop from 14 px to 13 px. Uppercase labels are not used in the app UI.

---

## 4. Spacing, layout and shape

### 4.1 Spacing scale

`4, 8, 10, 12, 14, 16, 18, 20, 24, 28, 32` px. Common uses:

| Value | Use |
|---|---|
| 8 px | Footer button gap, main top padding, tag gaps |
| 10 px | Bento and stats grid gap, policy-note top margin |
| 12 px | Header to content, section heading to content |
| 16 px | Tile horizontal padding, field spacing |
| 20 px | Screen padding, assessment padding, result horizontal padding |
| 28 px | Between major sections (`.section { margin-top: 28px }`) |
| 32 px | Bottom padding of the scrolling area |

### 4.2 Screen padding

- `--pad: 20px` at widths above 340 px.
- `--pad: 16px` at widths of 340 px or less. This uses a container query on the app viewport, so it follows the app's width, not the browser window's.

### 4.3 Radii

| Token | Value | Use |
|---|---|---|
| `--r-surface` | 20 px | Assessment surfaces, result card |
| `--r-tile` | 16 px | Bento tiles, payment box, chart box, policy note, suggestion buttons, compare table |
| `--r-control` | 14 px | Buttons, inputs, send button, blocked note |
| `--r-pill` | 999 px | Tags, chips, badges, verdict chips |
| Sheet | 24 px 24 px 0 0 | Bottom sheet |
| Chat bubble (user) | 18 18 6 18 px | User message |
| Desktop viewport | 28 px | Presentation only |

### 4.4 Borders

Everything is 1 px. Default `--border` (#E8E3DB). Secondary buttons, inputs and suggestion buttons use `--border-strong` (#D5CEC3). State surfaces use their state border colour (§2.3). The percentage underline is 2 px `--border-strong`, and turns `--brand-strong` on focus.

---

## 5. Screen scaffold

Every screen is a full-height flex column:

```
┌ header (flex: none) ─ safe-area top padding + 56 px row ┐
│ main  (flex: 1; overflow-y: auto) ─ the only scroller    │
└ footer (flex: none) ─ 12 px padding + safe-area bottom   ┘
```

- **Header:** background `--bg`. 56 px row with horizontal padding `pad − 12px`, so the 44 px back button's icon lines up with the content edge. The bottom border is transparent at rest and becomes `--border` once the content scrolls more than 2 px (160 ms transition). Title is 17/22/600. Optional subtitle is 14/18 in `--text-2`. Both truncate with an ellipsis.
- **Home header:** no back button. 20 px top, 12 px bottom padding. 28 px title plus a 16 px subtitle.
- **Main:** `padding: 8px var(--pad) 32px`, `overscroll-behavior: contain`, no horizontal overflow.
- **Footer:** `padding: 12px var(--pad) calc(12px + env(safe-area-inset-bottom))`, 1 px top border, 8 px gap between stacked buttons. The footer is a sibling of the scrolling area, not an overlay, so **it can never cover content**.
- `viewport-fit=cover` and `interactive-widget=resizes-content`: when the keyboard opens, the layout shrinks and the chat composer stays visible.

### Presentation

- At browser widths of 860 px or more: the app sits in a centred viewport, `width: 390px` (switchable to 320/375/430) and `height: min(844px, 100vh − 48px)`, with a 1 px #D2CBC1 border and a 28 px radius. There is no device frame. Background is #E6E2DC, and the developer panel sits to the right.
- Below 860 px: the app fills the screen (`100dvh`), with no border, no radius and no developer panel.

---

## 6. Components

### 6.1 Buttons

| Variant | Height | Background | Text | Border | Use |
|---|---|---|---|---|---|
| Primary | 52 px | `--brand-strong`; `:active` `--brand-pressed` | #FFF 17/600 | none | One per screen |
| Primary disabled | 52 px | `--disabled-bg` | `--disabled-text` | none | Review button while checking or without a result |
| Secondary | 48 px | `--surface`; `:active` `--surface-2` | `--text` | 1 px `--border-strong` | "Talk to a consultant", "Back to plan" |
| Ghost | 48 px | transparent | `--text` | none | "Edit plan", "Cancel" |
| Text link | min 44 px | transparent | `--brand-ink` 15/600, underline at 35 % opacity, 3 px offset | — | "Edit payment dates", "Reset to recommended" |
| Chip button | min 44 px | `--surface` | 15/600 | 1 px `--border-strong`, pill | "Try again", "Show 35% instead", quick replies |

All buttons are full width, with a 14 px radius and an 8 px icon gap. Press feedback is `scale(.985)` for 80 ms.

### 6.2 Icon button (back)

44 × 44 px, 12 px radius, 24 px chevron (stroke 2.2). Pressed state is a `--surface-2` background.

### 6.3 Assessment surface

20 px padding, 20 px radius, 1 px state border.
Heading 22/28/700 in the state ink colour. Copy 16/24 #3D3A35 with a 4 px top margin.
Figure block has an 18 px top margin. Label 14/20/500 #3D3A35. Figure: hero size, 700, tabular.

### 6.4 Bento grid (2 × 2)

`grid-template-columns: 1fr 1fr; gap: 10px`, 12 px below the section title.
Tile: `--surface`, 1 px `--border`, 16 px radius, padding 14 × 16 px (12 px at widths of 340 px or less), `min-height: 92px`.
Tile content: label 14/20 `--text-2` → value 18/24/650 (4 px gap) → optional meta 14/20 `--text-3` (2 px gap).
At 390 px each tile is 170 × 92 px. At 320 px each tile is 139 px wide, and "Remaining payment" may wrap to two lines.
There are no icons in tiles.

### 6.5 Row links (secondary actions)

Full-width rows, min height 56 px, 8 px vertical padding, 1 px `--border` dividers (top border on the list). Label 16/22/500, optional sub-line 14/20 `--text-3`, 20 px chevron in `--text-3`. Pressed state is `--surface-2`.
Used on A, B/B′ and F. Screen C uses the next-step grid (§6.5a) instead.

### 6.5a "What you can do" next-step grid (screen C)

A compact, asymmetric bento: one full-width suggestion card, two equal cards, then a quiet full-width link. It sits under the section title "What you can do" (20/26/650), with a 12 px gap.

```
┌──────────────────────────────────────────────┐
│ ✦ Ask OrderFit                            ↗  │  row 1: full width, warm tint
│ See what happens if something changes.       │
└──────────────────────────────────────────────┘
┌─────────────────────┐ ┌─────────────────────┐
│ ⚟                   │ │ ↱                   │  row 2: two equal columns,
│ Change payment      │ │ Other options       │         white, equal height
│ terms               │ │ Find another way    │
│ Try a different     │ │ forward.            │
│ payment plan.       │ │                     │
└─────────────────────┘ └─────────────────────┘
 ▥  See financial details                    ›     row 3: link, no card
```

**Grid:** `display: grid; grid-template-columns: minmax(0,1fr) minmax(0,1fr); gap: 10px`. Rows 1 and 3 use `grid-column: 1 / -1`. Row-2 cards stretch to equal height (grid default `align-items: stretch`).

**Cards (`.next-card`):**
- The whole card is one `<button>`, so the entire surface is tappable.
- Column flex, items aligned to the start, 4 px gap.
- Padding 14 × 16 px (14 px all round at widths of 340 px or less). Radius `--r-tile` (16 px). 1 px border.
- Default: `--surface` background with a `--border` border.
- Pressed: `--surface-2` background plus `scale(.985)` for 80 ms. No other animation.
- Content:
  - Icon 22 px in `--text-2`, with 2 px extra space below it.
  - Heading 16/22/600 `--text` (15/21 at 340 px or less). May wrap to two lines.
  - Supporting text 14/20 `--text-2`.
- No shadows, no gradients, no badges, no figures.

**Ask OrderFit card (`.next-card.is-ask`), row 1:**
- Background `--brand-tint` (#FFF1E7), border `--brand-tint-border` (#F6D3BA). Pressed: #FFE6D4.
- Header line: a 20 px sparkle in `--brand-ink`, an 8 px gap, then the heading on the same line. Supporting text sits below it.
- An 18 px up-right arrow in `--brand-ink`, absolutely positioned 14 px from the top and right edges. The right padding grows to 44 px (40 px at 340 px or less) so text never runs under the arrow.
- Text contrast: `--text-2` on the tint is 7.0 : 1.

**Financial details link (`.next-link`), row 3:**
- No background and no border. Visually secondary to the cards.
- Min height 48 px, 4 px horizontal padding, 2 px top margin, 12 px radius (visible only when pressed: `--surface-2`).
- Contents: 20 px bar-chart icon in `--text-3`, 10 px gap, the label "See financial details" at 15/600 `--text`, then a 20 px chevron in `--text-3`, right-aligned.

**Measured sizes in the prototype:**

| App width | Row 1 | Row 2 (each) | Row 3 |
|---|---|---|---|
| 320 px | 288 × 94 | 139 × 143 | 288 × 48 |
| 390 px | 350 × 75 | 170 × 145 | 350 × 48 |
| 430 px | 390 × 75 | 190 × 145 | 390 × 48 |

**Icons** (stroke 1.8 on a 24 px grid, round caps, `currentColor`):
- Sparkle: a filled four-point star.
- Sliders: two horizontal tracks with circular knobs.
- Branching path: a vertical line, with a curve branching right into an arrowhead.
- Chart: a baseline with three ascending bars.
- Arrow: up-right, stroke 2.

**When options are unavailable:** show only the options the order and the app support.
- If only one of the two row-2 cards is available, it spans both columns.
- If neither is available, omit row 2.
- Never show a dead or disabled card.

### 6.6 Ask OrderFit badge

Height 32 px, horizontal padding 12 px, pill. Background `--brand-tint`, border `--brand-tint-border`, text `--brand-ink` 14/600, 14 px spark glyph, 6 px gap. The hit area is extended to 44 px tall with a pseudo-element (`inset: -6px -2px`). Pressed state is #FFE6D4. It sits right-aligned in the "Make it work" heading row (min height 44 px).

### 6.7 Percentage control

```
     [ − ]    34%    [ + ]
       of the order value, paid upfront
            ✓ Recommended
 0%     Your limit 30%                         100%
 ●━━━━━━━━━━━━━○──────────────────────────────
            Recommended 34%   (only when moved)
```

- **Steppers:** 48 × 48 px circles, 1 px `--border-strong`, `--surface` background, 22 px plus/minus icons. Disabled at 0 % and 100 %. Gap to the number: 16 px (12 px at widths of 340 px or less).
- **Number:** text input, `inputmode="numeric"`, at most 3 digits, sized to its content in `ch`. Font per §3, caret `--brand-strong`. Wrapper is at least 120 px wide, with a 2 px bottom border (`--border-strong`, `--brand-strong` on focus). Selects all on focus. Enter or blur commits. ArrowUp/ArrowDown step by 1. Values over 100 clamp to 100. Empty on blur restores the current value.
- **Caption:** "of the order value, paid upfront", 14/20 `--text-2`, centred, 6 px top margin.
- **Status row:** min height 44 px, centred.
  - At the baseline: tag "✓ Recommended" (safe surface/ink) or "Current terms" (neutral).
  - Moved away: neutral tag "Your choice" plus the link "Reset to recommended" (or "Reset to current").
  - Tags are 28 px tall with 10 px horizontal padding, pill, 14/600.
- **Slider:** native `input[type=range]`, 0–100, step 1. 44 px hit height. Wrapper padding is 26 px top and 30 px bottom.
  - Track: 8 px tall, pill. Fill is `--brand` up to the thumb, and #E6E0D7 for the rest.
  - Thumb: 28 px white circle with a 2 px `--brand-strong` border and shadow `0 1px 3px rgba(31,29,26,.25)`. Focus ring is a 6 px `rgba(242,106,27,.25)` halo. On Firefox the thumb is 24 px.
  - Marker position: `left: calc(14px + (100% − 28px) × pct/100)`, centred, so markers line up with the thumb's centre.
  - **Baseline marker** (below the track): 2 × 10 px tick in `--safe-dot` and the label "Recommended 34%" (13/16/600, `--safe-ink`). It is a button that resets to the baseline. It is hidden while the thumb sits on the baseline, so the label isn't repeated.
  - **Policy marker** (above the track, only when a policy exists): label "Your limit 30%" (13/16/600, `--text-2`) above a 2 × 10 px tick in `--text-3`.
  - **End labels:** "0%" and "100%", 13 px `--text-3`, top-left and top-right of the slider area.
- There are no quick-select percentage buttons.

### 6.8 Payment breakdown

There is a heading row (min 44 px): "Payments" (16/22/600) on the left, and the "Edit payment dates" text link on the right.
Below it is one `--surface` box, 1 px `--border`, 16 px radius, split into two equal columns by a 1 px `--border` divider. Each column: padding 14 × 16 px (12 px at widths of 340 px or less), label 14/20 `--text-2`, value 20/26/700, meta 14/20 `--text-3`.
- Upfront meta: `"{pct}% · by {d Mon}"`, or `"No upfront payment"` at 0 %.
- Remaining meta: `"{100−pct}% · by {d Mon}"`.

### 6.9 Result card

20 px radius, padding 18 × 20 px, `min-height: 120px` so its height doesn't jump between states, `aria-live="polite"`.
Background and border change with state (160 ms transition). The content fades up 4 px over 160 ms whenever the state changes.

| State | Surface | Title (20/26/700) | Body |
|---|---|---|---|
| Checking | white / `--border` | Spinner (20 px, 2.5 px ring) plus "Checking your payment plan…" (17/600 `--text-2`) | Two skeleton bars (#EFEBE5) |
| Safe | safe | "This plan works." (safe ink) | Label "Cash above your reserve" plus figure 28/34/700 |
| Not safe (fixable) | adjustable | "This plan still needs changes." (adjust ink) | Label "Extra cash you still need" plus figure |
| Not safe (no feasible plan) | unsafe | "This plan still needs changes." (risk ink) | Same as above |
| Engine failure | white | "We couldn't check this plan." | "This isn't a problem with your order. Please try again." plus chip "Try again" |
| Prototype: no fixture | white | "This plan needs a fresh check." | Prototype-only note plus chip "Show {n}% instead" |
| Prototype: dates changed | white | "New dates need a fresh check." | Prototype-only note plus chip "Use original dates" |

The last two states exist only because the prototype has no engine. In production, every change triggers a real engine check, so those states don't occur. Production keeps **Checking**, **Safe**, **Not safe** and **Failure**.

### 6.10 Policy note

Shown under the result card (10 px gap) only when a business upfront limit exists. `--surface-2` background, 16 px radius, padding 14 × 16 px, 20 px info icon (`--text-2`), 15/22 text. It is deliberately neutral, not red or green, so it never looks like a financial verdict.

### 6.11 Review: key-value list and checks

- Key-value rows: 14 px vertical padding with 1 px dividers. Key 16/22 `--text-2` with a 14 px `--text-3` sub-line (the date). Value 18/24/650, right-aligned.
- Checks: three rows, 10 px vertical padding. 24 px circular icon (ok: safe surface and ✓; no: risk surface and ✕; waiting: `--surface-2` and •••). Name 14/20 `--text-2`, text 16/22/600.
- Blocked note (footer): `--surface-2`, 14 px radius, padding 12 × 14 px, 15/22, info or lock icon, bold lead "You can't confirm this plan yet."

### 6.12 Verdict chips (entry list)

26 px tall, 10 px horizontal padding, pill, 14/600, with an 8 px dot in the current colour. Variants: Safe (safe), Accept with changes (adjustable), Risky (unsafe), Confirmed (neutral).

### 6.13 Ask OrderFit (chat)

- **Context strip:** `--surface-2`, 16 px radius, padding 12 × 14 px, 14/20 text.
- **Intro:** title 24/30/700, copy 16/24.
- **Suggestions:** full-width buttons, min height 52 px, padding 12 × 16 px, 16 px radius, 1 px `--border-strong`, 16/22/500, 8 px gap.
- **Advisory line:** 14/20 `--text-3`.
- **User bubble:** right-aligned, max 85 % width, `--brand-tint` with a `--brand-tint-border` border, radius 18/18/6/18, padding 10 × 14 px.
- **Assistant message:** no bubble, full width, 16/24.
- **Provenance pill:** 24 px tall, 8 px horizontal padding, 13/600, with a 6 px dot.
  - "AI live · prototype demo" uses brand tint and brand ink.
  - "Template · prototype demo" uses `--surface-2` and `--text-2`.
- **Comparison table:** white, 1 px border, 16 px radius. Three columns `1.15fr 1fr 1fr`, rows padded 10 × 12 px at 14/20. Header row on `--surface-2`. Verdict text uses state ink colours.
- **"Your original order hasn't changed."** 15/600 with an 18 px check in `--safe-dot`.
- **Typing indicator:** three 8 px dots blinking at a 1 s rhythm.
- **Composer (footer):** input 48 px tall, 14 px radius, 16 px text (16 px stops iOS from zooming in). Focus ring is a 3 px `rgba(242,106,27,.18)` halo plus a `--brand-strong` border. Send button is 48 × 48 px, `--brand-strong`. Both are disabled while a reply is pending.

### 6.14 Bottom sheet (payment dates)

- Scrim `rgba(31,29,26,.4)`. The sheet is `--surface`, radius 24 px at the top, padding `8px var(--pad) calc(16px + safe-area-bottom)`, max height 90 %.
- Handle is 36 × 4 px `--border-strong`. Title 20/26/650. Intro 15/22 `--text-2`.
- Field: label 16/22/600, hint 14/20 `--text-3` (amount and %), native date input 48 px tall. Fields are 20 px apart.
- Error text: 15/22/600 in `--risk-ink`, `role="alert"`.
- Actions: primary "Save dates" plus ghost "Cancel", 8 px gap, 24 px top margin.
- The page behind becomes `inert`. Escape or a tap on the scrim cancels.

### 6.15 Financial details

The screen explains the business owner's finances in plain words. It is ordered by importance, and the comparison comes **before** the chart, so the impact is clear without reading a graph. The scroll area hides its scrollbar (`scrollbar-width: none`) but still scrolls normally. This applies to this screen only.

**Hierarchy (exact order):**
1. Header: back, "Financial details", customer name (standard header, §5)
2. Current payment plan row
3. Financial overview bento
4. "What happens if you take this order?" comparison
5. "How your cash changes" chart
6. "Understand your finances" actions: explanation card, then full calculation and report
7. Consultant support row (last row of the same grid)
8. Required disclaimer

```
Your current payment plan                 [10% upfront]
┌──────────────────────────────────────────────────┐
│ Extra money you need                             │  hero, full width
│ ৳3,00,000                                        │  (red / orange / green by verdict)
│ You need this amount to complete the order …     │
└──────────────────────────────────────────────────┘
┌──────────────────────┐ ┌───────────────────────┐
│ Lowest cash balance  │ │ Minimum cash to keep  │
│ −৳2,40,000           │ │ ৳60,000               │
└──────────────────────┘ └───────────────────────┘
┌──────────────────────────────────────────────────┐
│ [▦] Cash falls below your reserve from           │  only if it does
│     18 June 2026                                 │
└──────────────────────────────────────────────────┘
What happens if you take this order?
┌──────────────────────┐ ┌───────────────────────┐   stacks to 1 column
│ Without this order   │ │ With this order       │   at ≤ 340 px
│ Lowest cash balance  │ │ Lowest cash balance   │
│ ৳2,25,000            │ │ −৳2,40,000            │
│ ✓ Enough cash        │ │ ✕ Not enough cash     │
└──────────────────────┘ └───────────────────────┘
 Impact on your lowest cash balance      −৳4,65,000    (neutral strip)
How your cash changes
┌ readout · chart · legend · note · "Illustrative forecast · Prototype data ⓘ" ┐
Understand your finances
┌ What do these numbers mean? (tint, full width) ┐
┌ Full calculation ┐ ┌ Download report ┐
  Need some help? / Talk to a consultant      ›
Disclaimer
```

**Spacing:** screen padding `--pad` (20 px, or 16 px at 340 px or less). Grid gaps 10 px. Card padding 14 px (hero 16 px). Radius 16 px. 24 px between sections (`.fd-section`). Section titles on this screen are 19/25/650.

**1 · Current payment plan (`.fd-plan`):** a flex row (min 44 px), with the label and its sub-line on the left and a pill on the right.
- Label 16/22/600:
  - "Your current payment plan" when the draft equals the saved terms.
  - "Your adjusted payment plan" when it differs.
- Sub-line (adjusted only) 14/20 `--text-3`: "Not saved · saved terms are {saved}% upfront", or "Not saved · new payment dates" when only the dates changed.
- Pill: 30 px tall, 12 px horizontal padding, `--surface-2` with a 1 px `--border`, 14/650 tabular, text "{pct}% upfront".

**2 · Overview bento (`.fd-grid`):** `grid-template-columns: minmax(0,1fr) minmax(0,1fr); gap: 10px`.

- **Hero** (full width, 16 px padding, 1 px state border):
  - Label 15/22/600 #3D3A35.
  - Value `clamp(30px, 9cqi, 36px)`/1.1/700 tabular, in the state ink colour.
  - Explanation 14/20 #3D3A35.

  | Scenario (from the engine result) | Surface | Label | Explanation |
  |---|---|---|---|
  | Lowest cash below reserve, verdict `risk` | risk (#FDEDEC / #F3CFCC, value #A1292A) | Extra money you need | You need this amount to complete the order while protecting your minimum cash reserve. |
  | Lowest cash below reserve, verdict `adjust` | adjustable (#FFF3E5 / #F5DBBB, value #8F4409) | Extra money you need | same |
  | Lowest cash at or above reserve (safe) | safe (#EAF5EE / #CDE5D5, value #1D6A3D) | Cash above your reserve | Your cash stays this much above the amount your business needs to keep. |
  | No completed result | white / `--border` | "This plan hasn't been checked yet." or "We couldn't check this plan." | Go back to your payment plan to see its figures. / This isn't a problem with your order. Go back and try again. |

  A safe scenario never shows a funding-gap warning.
- **Two cards** (white, 1 px `--border`, 14 px padding, column flex so values stay bottom-aligned when a label wraps):
  - Labels 14/20 `--text-2`: "Lowest cash balance" and "Minimum cash to keep".
  - Values `clamp(19px, 6cqi, 24px)`/1.2/700 tabular. A negative value is shown in `--risk-ink`.
- **Date card** (full width, 12 × 14 px padding, flex, 12 px gap). Rendered **only** when the scenario has a first-day-below-reserve date.
  - 36 × 36 px icon tile, 10 px radius, `--risk-bg`, with a 20 px calendar icon in `--risk-ink`.
  - Label "Cash falls below your reserve from", 14/20.
  - Value is the long date ("18 June 2026"), 16/22/650.

**3 · Comparison (`.fd-cmp`):** two equal cards (same card style). At 340 px or less they stack to one column.
- Name 15/21/600 ("Without this order" / "With this order").
- Sub-line 13/18 `--text-3`: "Lowest cash balance", plus " · {pct}% plan" when adjusted.
- Value as in the cards above.
- Status: 18 px circle icon plus text, 14/20/600.
  - ✓ on `--safe-bg` with `--safe-ink` for "Enough cash".
  - ✕ on `--risk-bg` with `--risk-ink` for "Not enough cash".
  - "Not checked" in `--text-3`.
- Each card's colours come from **that scenario's own result**, never from its position.
- **Impact strip:** `--surface-2`, 16 px radius, padding 12 × 14 px. Label "Impact on your lowest cash balance" 14/20 `--text-2`, value 16/700 tabular, with "+" for positive changes. It is the difference between the two lowest balances. Never call it a loss, cost or profit.

**4 · Chart (`.fd-chart`):** white box, 1 px border, 16 px radius, 12 px padding.
- **Readout** (min height 62 px, 14/20, `aria-live="polite"`):
  - Default: "Touch the chart to see each date."
  - When a point is selected: the date in bold on its own line, then one item per line with an 8 px colour dot, the short name and the amount in bold.
- **SVG:** drawn at the box's real width, 200 px tall. Plot margins L 50, R 10, T 16, B 28.
  - At most four y ticks (nice steps of 50k/100k/200k/250k/500k), labelled 12 px #6F6961 in lakh notation.
  - Gridlines 1 px #F1EEE9. The zero line is #D5CEC3.
  - X labels: first, middle and last, short dates.
- **Lines:**
  - Without this order: #8F887E, 2 px solid.
  - With this order (the selected scenario): verdict colour (safe #2F8F5B / adjust #E07B12 / risk #D2433F), 3 px solid.
  - Saved terms (only when the plan is adjusted): verdict colour of the saved terms, 2 px dashed 6/4.
  - Minimum to keep: #6F6961, 1.25 px dashed 3/3. Labelled "Minimum to keep" (12/600 #57524B, right-aligned, with a white halo).
- **Shortfall shading:** the area between the selected line and the reserve line, wherever the line is below the reserve. Fill is the selected line's colour at 14 % opacity. **Not drawn** when the scenario never falls below the reserve.
- **Lowest point:** a 5 px white dot with a 2.5 px stroke in the line colour on the selected line, plus the label "Lowest {exact amount}" (12/700, white halo). The label sits above the dot, or below it near the top edge, and its x position is clamped inside the plot.
- **Interaction:**
  - Pointer down, drag or mouse hover snaps to the nearest data point. It draws a 1 px #57524B guide and 4.5 px dots on every line, and updates the readout.
  - The chart has `touch-action: pan-y`, so vertical swipes still scroll the page and horizontal drags read the chart.
  - The chart is focusable. Left and right arrow keys step through the points.
- **Legend:** flex-wrap with 6 × 14 px gaps. Items are 13/18 with 24 × 10 px line swatches, plus a shading swatch "Below what you need to keep" when the shading is drawn.
- **Note** (14/20 `--text`):
  - Shaded: "The shaded area shows when your cash falls below the amount your business needs to keep."
  - Safe: "Your cash stays above the dashed line, the amount your business needs to keep."
- **Prototype disclosure:** "Illustrative forecast · Prototype data" (13/18 `--text-3`) plus a 44 px info button. The button toggles one sentence: "The line shapes are made up for this prototype…". Production removes both and shows the real engine forecast.

**5 · Understand your finances:** reuses the next-step grid (§6.5a).
- Row 1 `.next-card.is-tint`: brand tint, 20 px book icon inline with the heading.
  - Heading: "What do these numbers mean?"
  - Text: "Understand your cash and financial risk in simple words."
  - Opens the explanation sheet.
- Row 2: two white cards.
  - "Full calculation" / "How we worked it out", 22 px calculator icon.
  - "Download report" / "Save as PDF", 22 px download icon.
- Row 3 `.fd-help`: no card. Min 56 px tall, 20 px speech-bubble icon, heading "Need some help?" 15/21/600, supporting text "Talk to a consultant" 14/20 `--text-2`, chevron. Pressed state is `--surface-2`.

**6 · Disclaimer:** 14/21 `--text-3`, 24 px top margin.

**Responsive:**
- At 320 px: comparison cards stack, label text may wrap, and values use `overflow-wrap: anywhere` so long amounts (or translated labels) never overflow.
- Verified with no horizontal overflow at 320, 390 and 430 px.

### 6.15a Financial explanation sheet

Opens from "What do these numbers mean?". Uses the bottom-sheet shell (§6.14): scrim, `role="dialog"`, page behind `inert`, Escape, scrim tap or "Got it" closes it, and focus returns to the trigger.
- Title: **Let's understand your numbers**. Sub-line: "{customer} · {pct}% upfront", plus " (not saved)" when adjusted.
- Three expandable rows (`.ex-btn`, min 56 px, `aria-expanded`). The first is open.
  - Each row: name 16/22/600, amount 16/22/700 tabular (negative in `--risk-ink`), and a chevron that rotates 90° when open.
  - Panel text is 15/22 `--text-2`.
  - Rows: Lowest cash balance, Minimum cash to keep, then **Extra money you need** (below reserve) **or** **Cash above your reserve** (safe).
- Every sentence is generated from the scenario's own figures:
  - **Lowest cash balance:**
    - Below zero: "At its lowest, your cash would go below zero. You would be {|lowest|} short, before keeping anything aside."
    - Otherwise: "This is the least cash your business would have at any point while doing this order."
  - **Minimum cash to keep:** "The money your business wants to keep aside at all times, for bills and emergencies."
  - **Extra money you need:** "This is the extra money you would need so your cash never drops below the amount you want to keep."
    - A breakdown box is added **only when the engine figures add up exactly**: `|lowest| + reserve = gap`, with lowest below zero. The box is `--surface-2`, 12 px radius, padding 10 × 12 px, 14/20. Rows: "To get your cash back to ৳0", "To keep your minimum cash", then a total row "Extra money you need" with a top divider. For Noor Fabrics: ৳2,40,000 + ৳60,000 = ৳3,00,000.
    - If the lowest balance is at or above zero and `reserve − lowest = gap`, the text becomes: "Your cash would drop to {lowest}. That is {gap} less than the {reserve} you want to keep."
    - Otherwise the generic sentence is shown and no split is claimed.
  - **Cash above your reserve:** "Your lowest cash ({lowest}) stays {margin} above the {reserve} you want to keep." This is shown only when the figures reconcile; otherwise a generic sentence is used.
- Without a completed result, the sheet says the plan hasn't been checked yet.

### 6.16 Toast

Inside the app viewport, 96 px above the bottom (plus safe area), max 360 px wide. Background #2A2723, white text, 12 px radius, padding 12 × 16 px, 15/21. Fades and slides 8 px over 160 ms and stays for 3.2 s. "Demo only." is shown bold in #FFD9BF. It is used for demo-only features and the "Dates saved" confirmation.

---

## 7. Touch targets

| Element | Size |
|---|---|
| Back button | 44 × 44 |
| Steppers | 48 × 48 |
| Slider hit area | full width × 44 |
| Slider thumb (visual) | 28 × 28 |
| Ask OrderFit badge | 32 visual, 44 hit |
| Text links, chip buttons | min 44 tall |
| Row links | min 56 tall |
| Next-step cards (C) | full card; row 1 ≥ 75 tall, row 2 ≥ 139 × 143 |
| Next-step link: See financial details (C) | full width × 48 |
| Order rows (entry) | min 76 tall |
| Primary buttons | 52 tall |
| Secondary and ghost buttons, inputs, send | 48 tall |

---

## 8. Motion

| Token / use | Duration | Easing |
|---|---|---|
| `--t-screen`: screen push | 220 ms | `cubic-bezier(.2,.8,.2,1)`. New screen slides 24 px from the right (forward) or left (back) and fades in |
| Outgoing screen | 160 ms | linear fade, then removed |
| `--t-fast`: result content, accordion, messages, header border, toast | 160 ms | same cubic-bezier, fade-up 4 px |
| Bottom sheet | 220 ms | slides up from 100 % |
| Simulated engine check | 450 ms after the last change | debounce (prototype only) |
| Success mark | 280 ms | scale .8 → 1 |

Nothing waits on an animation. Payment amounts update immediately. With `prefers-reduced-motion: reduce`, every animation and transition is effectively instant.

---

## 9. Responsive behaviour

| Width (app container) | Behaviour |
|---|---|
| 390 px (primary) | `--pad` 20 px. Hero figure about 37 px. Percentage about 58 px |
| 375 px | Same layout. Fluid type scales down slightly |
| 341–430 px | Same layout. Fluid sizes clamp at their maximum near 430 |
| 320–340 px | `--pad` 16 px. Tile and payment padding 12 px. Their labels 13 px. Stepper gap 12 px. Tile labels may wrap to two lines |

Fluid type uses `cqi` (container inline size), so it follows the app viewport's width, which is what matters in the desktop presentation. Production equivalent: scale from the window width.

Verified in the prototype: no horizontal overflow at 320, 375, 390 or 430 px.

---

## 10. Accessibility requirements

- Every text pair in §2 meets WCAG 2.1 AA (at least 4.5 : 1). The primary button is 4.9 : 1.
- All touch targets are at least 44 × 44 px (§7).
- The result card is an `aria-live="polite"` region with `aria-busy` while checking. The slider has `aria-valuetext` ("34% upfront").
- The steppers, the badge ("Ask OrderFit about this order") and the baseline marker have explicit accessible names.
- After each navigation, focus moves to the new screen's title. The sheet is `role="dialog"`, `aria-modal`, the page behind is `inert`, and focus returns to the trigger on close.
- Chart: `role="img"` with a text alternative listing each scenario's lowest value and the reserve. Line styles differ as well as colours.
- Financial meaning is never carried by colour alone. Every state has a text heading.
- The keyboard works everywhere. Escape closes the sheet. Focus rings: 3 px `rgba(196,71,10,.45)` with a 2 px offset.
- Respects `prefers-reduced-motion`.

---

## 11. Screen inventory

| ID | Screen | Entry | Primary action | Secondary |
|---|---|---|---|---|
| — | Latest order verdicts (prototype entry) | App start | Tap an order | — |
| A | Safe order details | Safe order | Confirm order → G | Edit payment terms (B in edit mode), See financial details (F) |
| B | Accept with changes (merged impact and payment terms) | Order needing changes | Review payment plan → G | Ask OrderFit (D), Edit payment dates (E), See financial details (F), Explore other options (demo) |
| B′ | Edit payment terms (B without the problem section) | A or C | Review payment plan → G | Same as B |
| C | Unsafe order | Risky order | — (no confirm) | "What you can do" grid: Ask OrderFit (D), Change payment terms (B′), Other options (demo), See financial details (F). Talk to a consultant (footer) |
| D | Ask OrderFit | Badge on B/B′, row on C | Send question | Suggested questions, quick replies |
| E | Payment date editor (bottom sheet) | "Edit payment dates" | Save dates | Cancel |
| F | Financial details | A, B, C | — | Explanation sheet (F-sheet), Full calculation, Download report (demo), Need some help? (consultant, demo), chart readout |
| F-sheet | Financial explanation (bottom sheet) | "What do these numbers mean?" on F | Got it | Expand each metric |
| G | Review payment plan | B, B′, A | Confirm order (only when all checks pass) | Edit plan / Back. When blocked: Change payment plan or Back to plan |
| G✓ | Order confirmed | G | Back to orders | — |

## 12. Component inventory

`ScreenScaffold` (Header, scrolling Main, Footer) · `HomeHeader` · `BackButton` · `AssessmentSurface` (safe/adjust/risk) · `HeroFigure` · `OrderIdentity` · `BentoGrid` / `Tile` · `RowLink` list · `NextStepGrid` (`NextStepCard`, `NextStepLink`) · `AskOrderFitBadge` · `PercentageControl` (Stepper ×2, PercentInput, StatusTag, ResetLink) · `PercentSlider` (BaselineMarker, PolicyMarker, EndLabels) · `PaymentBreakdown` · `PlanResultCard` (checking/safe/notSafe/failure) · `PolicyNote` · `ReviewKeyValueList` · `ReviewChecks` (cash safety / business policy / permission) · `BlockedNote` · `SuccessState` · `VerdictChip` · `OrderRow` · `ChatContextStrip` · `SuggestionButton` · `ChatMessage` (user/assistant) · `ProvenancePill` · `WhatIfComparison` · `TypingIndicator` · `Composer` · `BottomSheet` / `DateField` · `PlanPill` · `FinancialHero` · `MetricCard` · `ReserveDateCard` · `ScenarioComparison` / `ImpactStrip` · `CashChart` (readout, shading, lowest marker) / `ChartLegend` · `ExplanationSheet` / `MetricExplainer` · `HelpRow` · `Disclosure` · `Toast`.

---

## 13. Copy by financial state

Copy is exact, including punctuation and the curly or straight apostrophes used in the prototype.

### Safe order (A)
- Heading: **You're good to go.**
- Copy: You have enough cash to complete this order.
- Figure label: Cash above your reserve
- Primary: Confirm order · Secondary: Edit payment terms · See financial details
- Unsaved edits note: You have unsaved payment changes ({pct}% upfront). *Continue editing*

### Accept with changes (B)
- Heading: **Almost good to go.**
- Copy: A small change to your payment terms could make this order safe.
- Figure label: Extra cash you need → ৳1,00,000 (Rahman Traders)
- Solution heading: Make it work · Badge: Ask OrderFit · Lead: Get some money upfront
- Caption: of the order value, paid upfront
- Status: ✓ Recommended | Your choice + "Reset to recommended"
- Slider labels: 0% · 100% · Recommended 34% · Your limit 30%
- Payments: Payments · Edit payment dates · Upfront payment · Remaining payment · "{pct}% · by {d Mon}" · No upfront payment
- Primary: Review payment plan · Rows: See financial details · Explore other options ("Such as financing, where available")

### Edit payment terms (B′)
- Header: Edit payment terms · Heading: Payment terms · Lead: Choose how much your customer pays upfront
- Status: Current terms | Your choice + "Reset to current"

### Plan result
- Checking: **Checking your payment plan…**
- Safe: **This plan works.** · Cash above your reserve · {amount}
- Not safe: **This plan still needs changes.** · Extra cash you still need · {amount}
- Failure: **We couldn't check this plan.** · This isn't a problem with your order. Please try again. · *Try again*

### Business policy
- Above the limit: **Above your business limit.** Your business allows up to 30% upfront. This plan asks for {pct}%, so it can't be confirmed.
- Within the limit: Within your business limit. Your business allows up to 30% upfront.

### Unsafe order (C)
- Heading: **This order is risky.**
- Copy: Your current payment terms could leave your business short of cash.
- Figure label: Extra cash you need
- No-solution heading: We couldn't find a payment plan that makes this order safe.
- No-solution copy: Even if your customer paid everything upfront, your cash would still be {amount} below your reserve.
- Section: What you can do
  - Card: **Ask OrderFit** / See what happens if something changes.
  - Card: **Change payment terms** / Try a different payment plan.
  - Card: **Other options** / Find another way forward.
  - Link: See financial details
- Footer (secondary): Talk to a consultant

### Ask OrderFit (D)
- Header: Ask OrderFit / {customer}
- Context: About **{customer}** · {value} order. + "Your unsaved plan ({pct}% upfront) is kept for when you go back." or "Current terms: {pct}% upfront."
- Intro: **Let's make this order work.** / Ask what would happen if something changes.
- Suggestions: What if my customer pays only 10% upfront? · What if my supplier charges 5% more? (the unsafe order uses "What if my customer pays 50% upfront?")
- Advisory: Answers are advice only. Nothing here changes your order.
- Placeholder: Ask a what-if question
- Supported (live): "With {pct}% upfront ({amount}), your cash would still fall below your reserve, to {lowest} at its lowest." / "With {pct}% upfront ({amount}), your cash stays above your reserve. The lowest it gets is {lowest}."
- Supported (template): "What-if result: customer pays {pct}% upfront ({amount})."
- Comparison rows: Verdict · Lowest projected cash · Falls below reserve ("Yes, from {d Mon}" / "No"). Verdict labels: Safe · Needs changes · Risky
- Always: **Your original order hasn't changed.**
- Missing information (live): "I can check that, but I need one more thing: how much is your supplier charging for this order?" / (template): "Missing information: supplier cost for this order."
- Unsupported (live): "I can't answer that one. I can only check what-if questions about this order, like a different upfront payment or supplier cost." + *Talk to a consultant* / (template): "Unsupported question. Ask about upfront payment or supplier cost for this order."
- Provenance: AI live · prototype demo | Template · prototype demo

### Payment dates (E)
- Title: Payment dates · Intro: When should your customer pay? Changing a date means OrderFit checks your plan again.
- Labels: Upfront payment date · Remaining payment date · Hint "{amount} · {pct}%" or "No upfront payment in this plan"
- Errors: Please choose both dates. · The remaining payment can't be before the upfront payment.
- Actions: Save dates · Cancel · Toast: Dates saved. Checking your plan again.

### Financial details (F)
- Plan row: "Your current payment plan" / "Your adjusted payment plan" · "Not saved · saved terms are {saved}% upfront" / "Not saved · new payment dates" · pill "{pct}% upfront"
- Hero (unsafe): **Extra money you need** · "You need this amount to complete the order while protecting your minimum cash reserve."
- Hero (safe): **Cash above your reserve** · "Your cash stays this much above the amount your business needs to keep."
- Hero (no result): "This plan hasn't been checked yet." / "We couldn't check this plan."
- Cards: Lowest cash balance · Minimum cash to keep · "Cash falls below your reserve from" {d Month yyyy}
- Comparison: **What happens if you take this order?** · Without this order · With this order · Lowest cash balance · Enough cash / Not enough cash / Not checked · "Impact on your lowest cash balance"
- Chart: **How your cash changes** · "Touch the chart to see each date." · Minimum to keep · "Lowest {amount}" · legend: With this order ({pct}% upfront) · Saved terms ({pct}% upfront) · Without this order · Minimum cash to keep ({amount}) · Below what you need to keep
- Chart notes: shaded / safe sentences (§6.15) · prototype only: "Illustrative forecast · Prototype data" and "Prototype: there is no illustrative line for {pct}% upfront."
- Actions: **Understand your finances** · What do these numbers mean? / Understand your cash and financial risk in simple words. · Full calculation / How we worked it out · Download report / Save as PDF · Need some help? / Talk to a consultant
- Explanation sheet: **Let's understand your numbers** · sentences in §6.15a · Got it
- Disclosure: placeholder. Keep the existing mandatory text unchanged in production.

### Review (G)
- Header: Review / {customer} · Title: **Review payment plan** · Sub: {customer} · {value} order
- Rows: Upfront payment (by {date} / None) · Remaining payment (by {date})
- Checks: Cash safety: "Enough cash · {x} above your reserve" / "Short of cash · {x} below your reserve" / "Not checked yet". Business policy: "No upfront limit set" / "Within your 30% upfront limit" / "Above your 30% upfront limit". Your permission: "You can confirm orders" / "You can view this plan, but you can't confirm orders".
- Allowed: Confirm order · Edit plan (or Back)
- Blocked lead: **You can't confirm this plan yet.** followed by any of: "This plan leaves you short of cash." · "This plan needs to be checked first." · "Your business allows up to 30% upfront." · "Ask your business owner to confirm this order." Button: Change payment plan (fixable) or Back to plan (permission only).

### Confirmed (G✓)
- **Order confirmed** · {customer} · {pct}% upfront · payment rows · Back to orders. The prototype adds "Prototype: nothing was saved or sent." Production replaces this with the real record confirmation.

### Number and date formats
- Currency: `৳` followed by South Asian grouping (`৳3,00,000`). Negative values use the true minus sign U+2212 (`−৳50,000`).
- Dates: `25 Jun 2026` in full, `25 Jun` in short (meta lines).
