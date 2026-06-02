# Report Viewer — Product Requirements Document

> **Status:** Draft v1  
> **Author:** —  
> **Date:** 2026-06-01  

---

## 1. Executive Summary

**Problem:** The user generates many HTML reports and Markdown docs across workspaces and projects. Currently viewing requires either: (a) asking an AI assistant to render each file individually, or (b) opening files manually. No dedicated browse-and-preview experience exists.

**Solution:** A self-hosted, read-only report viewer that serves local HTML and MD files through a browsable directory interface with inline rendering. No upload. No write. Just preview.

**Target:** Single-user, zero-setup, zero-ops — `python3 app.py` and go.

---

## 2. User Personas

| Persona | Needs |
|---------|-------|
| **Primary user** | Browse reports quickly, render HTML inline, read MD docs, navigate directories without leaving browser |
| **Future: sharing** | Optional shareable links (behind CF tunnel), but not v1 |

---

## 3. Functional Requirements

### FR-1: Directory Browsing
- Show file tree starting from a configurable root (default: `~/projects`)
- Navigate into subdirectories
- Sort: directories first, then files, alphabetical
- Show file metadata: name, size, modified date
- Exclude junk dirs: `node_modules`, `__pycache__`, `.git`, `.venv`, `venv`, `.hermes`, `.memory`, `static`, `templates`, `backups`, `logs`, `data`

### FR-2: File Preview
- **HTML files** → render inline in an iframe or sandboxed viewer (full layout, CSS intact)
- **Markdown files** → render as formatted HTML (headings, tables, code blocks, links)
- **Image files** → display inline
- **Other files** → show raw text or download link
- NO edit/upload/delete — read-only

### FR-3: Quick Navigation
- Breadcrumb path at top
- "Go to workspace" shortcut
- "Go to ~/projects" shortcut
- History-based nav (back/forward browser buttons work)

### FR-4: Search (v2)
- Filter files by name as you type
- (Future: full-text search)

### FR-5: Dark Mode
- Default dark theme (matching Hermes WebUI aesthetic)
- Toggle light/dark

---

## 4. Non-Functional Requirements

| NFR | Target |
|-----|--------|
| **Startup time** | <1s (`python3 app.py`) |
| **Page load** | <200ms for directory listing |
| **Resource use** | <50MB RAM, near-zero CPU idle |
| **Security** | Read-only filesystem access; no write endpoints; no auth needed (single-user) |
| **Portability** | Single Python file, stdlib only (or minimal deps) |
| **Browser** | Works in Firefox, Chrome |

---

## 5. Architecture

### 5.1 Approach: File Server + Frontend

**Simplest:** A Python HTTP server (`http.server` or `Flask`) that:
1. Serves directory listings as HTML pages with file icons + metadata
2. Serves `.html` files as-is (browser renders natively)
3. Converts `.md` → HTML on-the-fly for inline preview

**Alternative (v2):** Single-page app (React/Vue) with API backend for directory listing + file content.

**Chosen for v1:** Server-rendered HTML with vanilla CSS/JS. Zero build step.

### 5.2 Data Flow

```
Browser ← HTTP → Python Server ← read → Local filesystem (~/projects, workspace)
```

### 5.3 Directory Layout

```
report-viewer/
├── app.py              # Main server (single file)
├── assets/
│   ├── style.css       # Dark theme
│   └── logo.svg        # Optional
├── docs/
│   └── PRD.md          # ← this file
└── README.md           # One-liner usage
```

---

## 6. UI Design

### 6.1 Layout

```
┌──────────────────────────────────────────┐
│ 🔍 [Search...]     🌙 ☀️                │ Header bar
├──────────────────────────────────────────┤
│ 📁 ~/projects/nq-signals/backtest-copilot│ Breadcrumb
├──────────────────────────────────────────┤
│ 📁 .. (parent)                           │
│ 📄 v3_1_comparison_report.html    12KB  │
│ 📄 v3_1_logic_explained.html       8KB  │ ← file list
│ 📄 tp3_report_final.html           15KB  │
│ 📄 LAPORAN_INVESTOR.md              6KB  │
│ ...                                       │
├──────────────────────────────────────────┤
│ [Content preview area — shown when       │
│  clicking a file below the fold]         │
│                                          │
│  (HTML renders inline, MD renders as     │
│   formatted text)                        │
└──────────────────────────────────────────┘
```

### 6.2 Color Palette

| Token | Dark | Light |
|-------|------|-------|
| bg | `#0d1117` (GitHub dark) | `#ffffff` |
| surface | `#161b22` | `#f6f8fa` |
| border | `#30363d` | `#d0d7de` |
| text | `#e6edf3` | `#1f2328` |
| accent | `#58a6ff` (blue) | `#0969da` |
| link | `#58a6ff` | `#0969da` |
| success | `#3fb950` | `#1a7f37` |

### 6.3 Typography
- `'Inter', -apple-system, sans-serif`
- Code: `'JetBrains Mono', 'Fira Code', monospace` for MD code blocks

---

## 7. File Icons

Use emoji for file type indicators:

| Type | Icon |
|------|------|
| Directory | `📁` |
| HTML | `📄` → or `🌐` |
| Markdown | `📝` |
| Image | `🖼️` |
| PDF | `📕` |
| Parent dir | `📂 ..` |

---

## 8. Implementation Plan

### Phase 1 (v1 — ~2h)
- [ ] Simple Python HTTP server with autoindex
- [ ] Serve HTML files natively (browser renders)
- [ ] Convert.md → HTML via Python markdown (stdlib or `markdown` lib)
- [ ] Dark theme CSS
- [ ] Directory browsing with junk dir filter
- [ ] Configurable root path via CLI arg or env var

### Phase 2 (v1.5 — ~1h)
- [ ] Breadcrumb navigation
- [ ] Quick-jump buttons (workspace, projects)
- [ ] File search/filter as-you-type
- [ ] Light/dark toggle

### Phase 3 (v2 — optional)
- [ ] CF tunnel config docs
- [ ] Optional nginx reverse proxy config
- [ ] PDF preview (embed PDF.js)

---

## 9. Dependencies (v1)

- Python **3.10+**
- `markdown` pip package (for MD→HTML conversion)
- OR: stdlib-only approach using `cgi`-based rendering (less pretty)

**Minimal deps goal:** `pip install markdown` + nothing else.

---

## 10. Success Criteria

- [ ] `cd ~/projects/report-viewer && python3 app.py` starts viewer on `:3000`
- [ ] Browse `~/.openclaw/workspace` and see HTML files
- [ ] Click HTML file → renders fully (CSS, tables, colors)
- [ ] Click .md file → renders formatted (headings, code, links)
- [ ] No junk dirs (node_modules, .git) shown
- [ ] Dark mode looks good on first load
