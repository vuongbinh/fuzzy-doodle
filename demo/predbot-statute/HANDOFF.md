# Handoff spec: PredBot, sentencing assistant

Reference build: `demo/predbot-statute/` (open `index.html` in a browser; no build step).

| File | Role |
|------|------|
| `tokens.css` | Every colour, font, size, space, duration and easing. The single source of truth. |
| `base.css` | Reset and global rules (focus ring, overflow, reduced motion, headings). |
| `statute.css` | Page and component styles. Uses tokens only; no literal colours or fonts. |
| `statute.js` | Demo engine (keyword rules) plus rendering and the language toggle. |
| `index.html` | Markup, in Vietnamese by default. |

The engine in `statute.js` is a **stand-in**. Implement the UI against the data contract in [§ 10](#10-data-contract), not against the keyword rules.

---

## 1. Overview

PredBot reads the facts of a criminal case, written in plain language, and estimates the sentence under the **Penal Code of Viet Nam 2015, amended 2017** (Bộ luật Hình sự 2015, sửa đổi, bổ sung 2017).

- **Users:** law students, legal researchers and the general public who want to understand how the Code would apply. Not lawyers making real decisions, so the disclaimer is always visible.
- **Language:** Vietnamese is the primary language and the default. English is secondary, switched in the top bar.
- **Concept:** the page reads like a **court judgment**, not a chat app. Each question becomes a numbered case: the facts as given, numbered findings, the estimated term set large, and the article's full clause table with the applicable clause filled in ink.
- **Signature element:** the **clause table** (`.ladder`). It shows where the case sits in the whole article, not only one number. Keep it.

### Design direction

| Aspect | Decision | Why |
|---|---|---|
| Palette | Warm off-white paper with near-black ink, and one ink-blue accent | Reads like a printed statute book. A dark theme was rejected as too dark and not legal. |
| Display type | Noto Serif Display 400 (high-contrast serif) | Legal and formal, and it includes Vietnamese characters. Bodoni Moda was dropped because it has none. |
| Body type | Geist 400/500 | A plain sans next to the serif keeps the body readable. Includes Vietnamese. |
| Figures | Geist Mono, tabular | Clause numbers and terms line up in columns. |
| Corners | Square, radius 0 everywhere | Printed-document feel. No rounded corners, no shadows, no gradients. |
| Accent use | Under 5% of any screen: links, focus ring, hover underline | The emphasis is the ink-filled clause row, not colour. |

---

## 2. Layout

The page is a vertical flex column (`body { min-height: 100dvh }`) in three parts:

```
┌───────────────────────────────────────────────────────────┐
│ PredBot   Bộ luật Hình sự 2015…   [Tiếng Việt|English] [Vụ việc mới] │  ← .bar, max 1440px
├───────────────────────────────────────────────────────────┤
│            ┌───────── 48rem (768px) ─────────┐            │
│            │  Opening (empty state)  OR      │            │  ← .record
│            │  Case 1, Case 2, … (the record) │            │
│            └─────────────────────────────────┘            │
├───────────────────────────────────────────────────────────┤
│            Tình tiết vụ việc                              │
│            [ textarea ……………………………… ] [Dự đoán]          │  ← .composer, sticky bottom
│            disclaimer                                     │
└───────────────────────────────────────────────────────────┘
```

| Region | Width | Padding | Notes |
|---|---|---|---|
| `.bar` | `--container` (1440px), centred | `--space-md` vertical, `--gutter` horizontal | Bottom border `--rule-hair` `--color-rule` |
| `.record` | max `48rem`, centred | `--space-2xl` top, `--space-lg` sides, `--space-xl` bottom | One reading column like a judgment. **Never widen it**: line length is what keeps the findings readable. |
| `.composer` | full width; inner max `48rem` | inner `--space-md` / `--space-lg` | `position: sticky; bottom: 0`, top border `--color-rule-2` |

At 1920px and wider the gutters grow; the column and the bar's content do not.

---

## 3. Design tokens

Use the token names. Hex values are sRGB approximations of the OKLCH source values, for tools that need hex.

### Colour

| Token | OKLCH | ≈ Hex | Usage |
|---|---|---|---|
| `--color-paper` | 96.5% 0.016 82 | `#F9F3E8` | Page ground, composer ground, text on the ink-filled row |
| `--color-paper-2` | 93.5% 0.02 80 | `#F1E8DB` | Facts quotation box, hover fills, disabled button |
| `--color-paper-3` | 89% 0.024 78 | `#E4D9CA` | Skeleton bars, pressed buttons |
| `--color-ink` | 17% 0.012 60 | `#130E0A` | Headings, primary button, toggle border, applicable clause row |
| `--color-ink-2` | 28% 0.014 60 | `#2E2722` | Body text, findings, primary button hover |
| `--color-muted` | 49% 0.014 65 | `#665F58` | Labels, captions, table heads, disclaimer, placeholder |
| `--color-rule` | 80% 0.018 75 | `#C5BCB1` | Hairline dividers, table rows |
| `--color-rule-2` | 66% 0.02 72 | `#9A9085` | Composer top border, input border, the double rule over the table |
| `--color-accent` | 45% 0.18 262 | `#144BB7` | Link and hover underlines only |
| `--color-focus` | 50% 0.18 262 | `#235BC8` | Focus ring |
| `--color-error` | 52% 0.19 27 | `#BE2323` | Left rule on the "not recognised" findings |

Do not add a second accent, a warm accent or coloured backgrounds. "Not recognised" is shown with an error rule, not a red box.

### Type

| Token | Value | Usage |
|---|---|---|
| `--font-display` | "Noto Serif Display", ui-serif, Georgia, serif | h1, h2, wordmark, estimated term. Weight 400 only. |
| `--font-body` | "Geist", ui-sans-serif, system-ui, sans-serif | Everything else. 400 body, 500 labels, controls, emphasis. |
| `--font-outlier` | "Geist Mono", ui-monospace, monospace | Clause number and term columns of the table only. |
| `--tracking-display` | -0.02em | Display headings |

Google Fonts URL:
`https://fonts.googleapis.com/css2?family=Noto+Serif+Display:wght@400&family=Geist:wght@400;500&family=Geist+Mono:wght@400&display=swap`

**Any font substitute must include the Vietnamese subset.** Check that the stacked accents in ệ, ở and ữ render in the same face, not a fallback.

| Element | Font | Size | Line height | Colour |
|---|---|---|---|---|
| Wordmark | display | `--text-2xl` (1.728rem) | 1.05 | ink |
| Opening h1 | display | `clamp(2.4rem, 5vw, 3.6rem)`, max 16ch | 1.02 | ink |
| Case h2 ("Vụ việc 1") | display | `--text-3xl` (2.074rem) | 1.02 | ink |
| Estimated term | display, lining figures | `clamp(2.6rem, 6vw, 4.2rem)` | 1.02 | ink |
| Lead paragraph | body 400 | `--text-lead` (1rem) | 1.45 | ink-2 |
| Facts quotation | body 400 | `--text-lg` (1.2rem) | 1.55 | ink |
| Findings | body 400; `strong` 500 in ink | `--text-md` (1rem) | 1.6 | ink-2 |
| Label, caption, table head | body 500 | `--text-sm` (0.875rem) | 1.55 | muted |
| Table cells | body / mono | `--text-sm` | 1.55 | ink |
| Disclaimer | body 400 | `--text-xs` (0.75rem) | 1.55 | muted |

Rules: headings are sentence case and roman (no italics in headings). Labels are never uppercase or letter-spaced. Body text is never below 16px.

### Space, lines and motion

| Token | Value | Usage |
|---|---|---|
| `--space-2xs` | 4px | Gap inside the estimated-term block |
| `--space-xs` | 8px | Label to content, composer stack gap |
| `--space-sm` | 12px | Between findings, table cell padding, input padding |
| `--space-md` | 16px | Facts box vertical padding, bar vertical padding |
| `--space-lg` | 24px | Gap between case parts, button horizontal padding |
| `--space-xl` | 40px | Bottom padding of the record |
| `--space-2xl` | 64px | Top padding of the record, desktop gutter |
| `--space-3xl` | 96px | Gap between cases |
| `--rule-hair` | 1px | Every divider |
| `--radius-card` | 0 | All corners |
| `--dur-short` | 220ms | All state transitions |
| `--ease-out` | cubic-bezier(0.16, 1, 0.3, 1) | All state transitions |
| `--ease-in-out` | cubic-bezier(0.65, 0, 0.35, 1) | Skeleton pulse |

---

## 4. Components

| Component | Class | Variants or props | Notes |
|---|---|---|---|
| Top bar | `.bar` | none | Wordmark (link home), scope line, language toggle, "New case" button |
| Language toggle | `.lang` | `lang: 'vi' \| 'en'` | Two square cells in a 1px ink frame. The active cell has a 2px ink underline and `aria-pressed="true"`. |
| Button | `.btn` | `--primary` (ink fill, paper text), `--secondary` (ink outline) | 48px tall, square, Geist 500 at `--text-sm`. One primary per screen: "Dự đoán". |
| Sample case | `.sample` | text | Full-width text row with a hairline below and an underline on hover. Clicking submits that text as a case. |
| Case | `.case` (`li` in `ol.cases`) | `n`, `facts`, `result` | Header (h2 + label + facts box), then the body |
| Facts quotation | `blockquote.facts` | text | `--color-paper-2` ground, 2px ink left rule. The user's text, **always shown as typed** (it is never translated). |
| Findings | `ol.findings` | normal, `--error` | Numbered paragraphs; markers in muted tabular numerals |
| Estimated term | `.ruling` | term, citation | Label, then the term in large display type, then the citation line. Hairlines above and below. |
| Clause table | `table.ladder` | `clauses[]`, `current` | 3px double rule on top, caption above. The current row has `aria-current="true"` and is filled ink with paper text. |
| Composer | `form.composer` | none | Label, textarea and submit button in one row, disclaimer below |
| Skeleton | `.skeleton` | none | Three 0.9em bars in `--color-paper-3`, the last at 60% width |

### Findings content, in this order

1. The offence and article. VI: "Hành vi được mô tả có dấu hiệu của **tội {tên tội}**, quy định tại Điều {n}." Use "có dấu hiệu của" (shows signs of); never state that the crime is proven.
2. Why the clause applies, then the clause and its range: "… Áp dụng **khoản {k}**, khung hình phạt từ {min} đến {max} năm tù[, tù chung thân][ hoặc tử hình]."
3. Mitigating circumstances (Điều 51), or "Không có tình tiết giảm nhẹ (Điều 51)."
4. Aggravating circumstances (Điều 52), or "Không tính thêm tình tiết tăng nặng (Điều 52)." A circumstance already used to choose the clause is **not** listed here (Điều 52(2)).
5. Only when there are 2 or more mitigating circumstances: the Điều 54 note about sentencing below the minimum.

### Formatting rules (Vietnamese)

| Thing | VI | EN |
|---|---|---|
| Term | `2 năm 6 tháng tù` | `2 years 6 months` |
| Under 1 year | `6 tháng` | `6 months` |
| Range | `từ 2 năm đến 7 năm tù` | `2 to 7 years` |
| Extra penalties | `, tù chung thân hoặc tử hình` | `, life or death` |
| Money | `60 triệu đồng`, `2 tỷ đồng` | `60 million VND`, `2 billion VND` |
| Decimal | comma: `0,1 gam` | point: `0.1 g` |
| Article and clause | `Điều 173, khoản 2` | `Article 173, clause 2` |
| List join | `a; b và c` | `a; b and c` |

---

## 5. States and interactions

### Screen states

| State | When | What shows |
|---|---|---|
| **Empty** | First load, or after "New case" | `.opening`: h1, lead paragraph and 4 sample cases. The case list is empty. |
| **Loading** | After submit, about 700ms in the demo (real latency in production) | New case appended with h2 and facts. Body shows the label "Đang tra cứu Bộ luật" and 3 skeleton bars; `aria-busy="true"`. Submit button disabled. |
| **Full** | Result returned | Findings, then the estimated term, then the clause table |
| **Not recognised** | No offence matched | Two findings with an error left rule: the list of offences covered, then a hint to add the act and the amount, injury rate or weight |
| **Service error** *(not in demo; add it)* | Network or API failure | The same layout as "not recognised", with the text "Không thể kết nối. Vui lòng thử lại." and a secondary "Thử lại" button that re-sends the same facts |

The opening hides once the first case is submitted. Cases stack in order, and each new one scrolls to the top of the viewport.

### Control states

| Element | Default | Hover | Active | Focus-visible | Disabled |
|---|---|---|---|---|---|
| Primary button | ink fill, paper text | `--color-ink-2` fill | `--color-paper-3` fill, ink text | 2px `--color-focus` outline, 2px offset, instant | paper-2 fill, rule border, muted text, `cursor: progress` |
| Secondary button | transparent, ink outline | paper-2 fill | paper-3 fill | same ring | same as primary |
| Language cell | muted text | ink text | paper-2 fill | same ring | n/a |
| Language cell, active | ink text, 2px ink underline | same | same | same ring | n/a |
| Sample case | ink text, transparent underline | accent underline appears | paper-2 fill | same ring | n/a |
| Textarea | rule-2 border | ink-2 border | n/a | same ring | n/a |
| Wordmark | ink, no underline | 2px accent underline | n/a | same ring | n/a |

Hover state changes use `--dur-short` with `--ease-out`. The focus ring never animates (`transition: none`).

### Input behaviour

- **Enter** submits; **Shift+Enter** adds a new line.
- Empty or whitespace-only input does nothing; the field is `required`.
- The field clears after submit. The text stays in the case's facts box.
- The textarea resizes vertically only, minimum 48px.

### Language toggle

- Default `vi`. The choice is saved in `localStorage` under the key `predbot-lang` and restored on the next visit.
- Switching updates `<html lang>`, `document.title`, every static string, the placeholder, the toggle's `aria-label` and `aria-pressed`, and **re-renders every existing case** in the new language. A case still loading keeps loading and renders in the new language.
- The user's facts text is never translated.

---

## 6. Responsive behaviour

| Breakpoint | Changes |
|---|---|
| > 60rem (960px) | Default. `--gutter` is 64px. |
| ≤ 60rem | `--gutter` becomes 24px. The column is already narrower than the screen, so nothing else changes. |
| ≤ 40rem (640px) | `--gutter` becomes 16px. The scope line in the bar hides and the wordmark takes its space. The headings scale down through their `clamp()` values. |

The clause table keeps all 3 columns on phones. The term column does not wrap (`white-space: nowrap`), and the "applies when" column wraps. Check this at 360px with the longest Vietnamese row: Điều 168, khoản 2 (about 110 characters).

`overflow-x: clip` is set on `html` and `body`. Use `clip`, not `hidden`, and never `100vw`.

---

## 7. Edge cases

- **Long facts:** there is no character limit in the demo. Recommended: 2,000 characters, with a muted counter shown from 1,800 ("1 800 / 2 000"). The facts box wraps and never truncates.
- **Long Vietnamese strings:** Vietnamese runs 10 to 30% longer than English here. The opening h1 is capped at 16ch and wraps with `text-wrap: balance`. Buttons must not truncate: "Vụ việc mới" and "Dự đoán" are short, but any new label must be checked in Vietnamese first.
- **Many cases:** the list grows without limit. Recommended: keep the last 20 in the DOM and say "Đã ẩn các vụ việc cũ hơn" above them.
- **No amount, injury rate or weight given:** the base clause applies, and the finding says so explicitly. Never guess a figure.
- **Life imprisonment or death penalty:** shown inside the range text and in the table's term column. Never shown as a number.
- **Two or more mitigating circumstances:** show the Điều 54 finding.
- **Slow responses:** the skeleton stays as long as needed. After 10 seconds, add the label "Vẫn đang xử lý…".
- **JavaScript off:** the opening and composer render in Vietnamese, plus a `<noscript>` line saying the assessment needs JavaScript.
- **Fonts fail to load:** the fallbacks are Georgia and the system sans. Both carry Vietnamese.

---

## 8. Motion

| Element | Trigger | Animation | Duration | Easing |
|---|---|---|---|---|
| Buttons, toggle, samples | hover or press | background, text or underline colour | `--dur-short` 220ms | `--ease-out` |
| Skeleton bars | loading | opacity 0.4 to 1, alternating, infinite | 1.1s | `--ease-in-out` |
| New case | appended | `scrollIntoView({ block: 'start' })`, no animation | n/a | n/a |

Nothing else moves: no entrance animations or scroll reveals. Only `opacity`, `color` and `background-color` animate; never width, height or position, and never `transition: all`. With `prefers-reduced-motion: reduce`, `base.css` cuts every animation and transition to 0.01ms.

---

## 9. Accessibility

- **Focus order:** wordmark, Tiếng Việt, English, "Vụ việc mới", then sample cases 1 to 4 (when the opening is visible), then the textarea, then "Dự đoán". The case content is read, not tabbed through.
- **Landmarks:** `header.bar`, `main.record`, and the `form` for the composer.
- **Live region:** `ol#cases` has `aria-live="polite"`. Each case body has `aria-busy="true"` while loading, removed when it renders.
- **Language toggle:** `role="group"` with a localised `aria-label` ("Ngôn ngữ" / "Language"). Each button carries `aria-pressed` and its own `lang` attribute, so screen readers pronounce "Tiếng Việt" correctly in English mode.
- **Document language:** `<html lang>` follows the toggle so screen readers switch voice.
- **Table:** a real `<table>` with `<caption>`, `<th scope="col">`, and `aria-current="true"` on the applicable clause row. The ink fill is not the only signal.
- **Labels:** the textarea has a visible `<label>` ("Tình tiết vụ việc").
- **Targets:** buttons are 48px tall; toggle cells and sample rows at least 40 to 44px.
- **Contrast** (measured on the hex values, against `--color-paper`): ink 17.4:1, ink-2 13.3:1, muted 5.7:1 (5.2:1 on paper-2), accent 7.0:1, error 5.5:1. All pass AA for small text. Paper on the ink row matches ink on paper. Check any new colour against `--color-paper` at 4.5:1 minimum.
- **Keyboard:** Enter submits, Shift+Enter adds a new line, and every control works with Tab, Enter and Space.

---

## 10. Data contract

Replace `assess()` in `statute.js` with an API call. The UI needs this response; all strings are pre-localised or carry both languages.

```ts
type Localised = { vi: string; en: string };

type Clause = {
  min: number;      // years; 0.5 = 6 months
  max: number;      // years
  life: boolean;    // tù chung thân available
  death: boolean;   // tử hình available
  when: Localised;  // "applies when" text
};

type Assessment = {
  offence: {
    article: number;          // 173
    name: Localised;          // { vi: "trộm cắp tài sản", en: "theft" }
    nameVi: string;           // "Trộm cắp tài sản", shown in English mode
  };
  clause: number;             // 1-based index into ladder
  why: Localised;             // the reason the clause applies
  ladder: Clause[];           // every clause of the article, in order
  mitigating: Localised[];    // Article 51 circumstances found
  aggravating: Localised[];   // Article 52 circumstances counted (not those used for the clause)
  estimateYears: number;      // rounded to 0.5
  confidence?: number;        // 0 to 1; not shown yet, see § 11
};

// POST /assess  { facts: string }  →  Assessment | { unrecognised: true }
```

**Re-rendering on a language switch must not call the API again**: keep each result and re-render it in the other language.

---

## 11. Open questions for product and legal

1. **Legal review:** the clause ranges and Vietnamese clause descriptions in the demo were written from memory and paraphrased. They must be checked against the official text of the Penal Code 2015 (amended 2017) before release.
2. **Confidence:** the model will produce a confidence score. Should it be shown? If so, show it as words ("Độ tin cậy: thấp") under the estimated term, not as a percentage.
3. **Similar judgments:** a planned section that lists 3 to 5 published court judgments with similar facts under the clause table.
4. **Saving and exporting cases:** not in scope yet.
5. **Offences covered:** the demo covers 7 articles (123, 134, 168, 173, 174, 249, 260). The full list depends on the model.
