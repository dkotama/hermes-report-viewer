# Design

## Color Palette

Strategy: **Restrained** — pure white surface, ink-near-black, olive primary (brand seed hue 110°), GitHub blue for all interactive/link states. The surface is invisible; content does the work.

Scene anchor: "Developer browsing local reports at a desk — quiet white light, the interface a clean glass pane in front of the file."

```css
:root {
  /* Surface */
  --color-bg:       oklch(1.000 0.000 0);       /* pure white */
  --color-surface:  oklch(0.970 0.003 265);     /* GitHub #f6f8fa — panel bg, table zebra */
  --color-border:   oklch(0.875 0.008 265);     /* GitHub #d0d7de — dividers, row lines */

  /* Text */
  --color-ink:      oklch(0.175 0.012 265);     /* GitHub #1f2328 — body text */
  --color-muted:    oklch(0.490 0.010 265);     /* GitHub #636c76 — metadata, secondary */

  /* Brand / Interactive */
  --color-primary:  oklch(0.520 0.090 110);     /* olive — directory icons, folder accent */
  --color-accent:   oklch(0.480 0.175 260);     /* GitHub blue #0969da — links, hover, focus */
  --color-accent-hover: oklch(0.400 0.175 260); /* darker on hover */

  /* Semantic */
  --color-success:  oklch(0.500 0.140 145);     /* GitHub green #1a7f37 */
  --color-subtle:   oklch(0.970 0.008 110);     /* pale olive tint — directory row hover */
}
```

Text on `--color-accent` fills (badges, active state pills): use `oklch(1.000 0.000 0)` (white).
Text on `--color-primary` fills: use `oklch(1.000 0.000 0)` (white).

## Typography

```css
:root {
  --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  --font-mono: 'JetBrains Mono', 'Fira Code', 'Cascadia Code', monospace;

  /* Scale — 1.25 ratio */
  --text-xs:   0.75rem;   /* 12px — badges, metadata */
  --text-sm:   0.875rem;  /* 14px — file list rows, secondary UI */
  --text-base: 1rem;      /* 16px — body, breadcrumb */
  --text-lg:   1.25rem;   /* 20px — section headings in MD preview */
  --text-xl:   1.5625rem; /* 25px — page heading, h1 in rendered MD */

  --leading-tight:  1.25;
  --leading-normal: 1.5;
  --leading-prose:  1.7;
}
```

File list rows: `--text-sm`, `--font-sans`, `--color-ink`.
Metadata (size, date): `--text-xs`, `--color-muted`.
Rendered markdown body: `--text-base`, `--leading-prose`, max `68ch`.
Code blocks: `--font-mono`, `--text-sm`, surface bg.

## Spacing

```css
:root {
  --space-1:  4px;
  --space-2:  8px;
  --space-3:  12px;
  --space-4:  16px;
  --space-6:  24px;
  --space-8:  32px;
  --space-12: 48px;
}
```

Row height in file list: 40px. Header bar: 48px. Breadcrumb padding: `--space-3` vertical, `--space-4` horizontal.

## Layout

### Page: Directory Listing

```
┌──────────────────────────────────────────────────────┐  48px header
│  report-viewer   ~/projects/nq-signals   🔍 [filter] │
├──────────────────────────────────────────────────────┤
│  📂 ..                                               │  parent row
│  📁 backtest-copilot/              —      Jun 1      │
│  🌐 v3_1_comparison_report.html   12 KB   May 28     │  file rows
│  📝 LAPORAN_INVESTOR.md            6 KB   May 27     │
│  ...                                                  │
└──────────────────────────────────────────────────────┘
```

- Full-width, single column. No sidebar.
- Header: sticky, 1px bottom border in `--color-border`. Left: app name + breadcrumb path chips. Right: search input.
- File table: no visible `<table>`, flex rows. Three columns: icon+name (flex-grow), size (80px fixed, right-align), date (100px fixed, right-align).
- Row hover: bg `--color-subtle` (pale olive). Cursor pointer.
- Directories listed first, then files, both alpha-sorted.

### Page: File Preview

```
┌──────────────────────────────────────────────────────┐  48px header
│  ← back   ~/projects/nq-signals/report.html          │
├──────────────────────────────────────────────────────┤
│                                                      │
│   [full viewport: iframe (HTML) or rendered MD]      │
│                                                      │
└──────────────────────────────────────────────────────┘
```

- Header: ← back link (accent color), path.
- HTML files: `<iframe>` full viewport height minus header, `sandbox="allow-same-origin allow-scripts"`.
- MD files: rendered HTML, centered column, `max-width: 72ch`, `--leading-prose`.
- Image files: centered, `max-width: 100%`, `max-height: calc(100vh - 48px)`.
- Other: `<pre>` raw text in `--font-mono --text-sm`.

## Components

### FileRow

Flex row, 40px height, full-width clickable. `<a>` wrapping entire row (no nested links).

```
[icon 20px] [name flex-grow] [size 80px] [date 100px]
```

Icon choices:
- `📁` directory — color `--color-primary`
- `🌐` .html
- `📝` .md
- `🖼️` image
- `📕` .pdf
- `📄` other

### Header / Breadcrumb

Sticky top bar. Breadcrumb is a series of `<a>` segments separated by `/`, each segment links to that directory. Current segment (leaf) is ink-colored, not a link.

### SearchFilter

`<input type="search">` — filters visible rows client-side on `input` event. Placeholder: "Filter files…". Width: 200px. Right-aligned in header.

### Preview Header

Minimal: `← Back` link left, file path center/left. No other chrome.

## Motion

Minimal. Row hover: `background-color 80ms ease-out`. No entrance animations — this is a utility, not a showcase. Reduced motion: no change needed (transitions already near-instant).

## Breakpoints

Single breakpoint at 600px: below it, hide `size` column, shorten `date` to just the date (no time). The tool is desktop-first but readable on tablet.
