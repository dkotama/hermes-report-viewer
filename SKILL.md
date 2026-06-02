---
name: hermes-report-viewer
description: After saving any HTML, Markdown, or PDF report, surface a direct viewer link. Knows how to compute the URL from a file path and how to instruct the user to generate a share token for external access.
origin: custom
version: 1.0.0
---

# Hermes Report Viewer

A self-hosted read-only file browser. When Hermes saves an analysis report or research document, surface the viewer URL so the user can open it instantly — no manual navigation required.

## Deployment config

> **Setup:** Fill in these values once for your deployment.

```
VIEWER_LOCAL_URL = http://localhost:3002
VIEWER_PUBLIC_HOST =                      # leave blank if no public domain
VIEWER_ROOT = /path/to/your/projects
```

---

## When to activate

After saving or updating any of these file types under `VIEWER_ROOT`:

- `.html` — analysis reports, output pages
- `.md` — research documents, summaries
- `.pdf` — exported reports

---

## How to build the link

Compute `relpath` = file's absolute path relative to `VIEWER_ROOT`, then URL-encode it (`/` → `%2F`).

```python
import os, urllib.parse

relpath  = os.path.relpath("/abs/path/to/report.html", VIEWER_ROOT)
url_path = urllib.parse.quote(relpath, safe="")

link = f"{VIEWER_LOCAL_URL}/view?path={url_path}"
```

**Examples** (assuming `VIEWER_ROOT = /path/to/your/projects`):

| Saved file | Link |
|---|---|
| `.../signals/analysis.html` | `http://localhost:3002/view?path=signals%2Fanalysis.html` |
| `.../research/REPORT.md` | `http://localhost:3002/view?path=research%2FREPORT.md` |
| `.../macro/Q2_summary.pdf` | `http://localhost:3002/view?path=macro%2FQ2_summary.pdf` |

---

## Response template

After every confirmed file save, append:

> View: `<link>`
> To share externally: open the link → click **Share** → copy the 30-day token link.

Only include the public variant if `VIEWER_PUBLIC_HOST` is set:
```
https://<VIEWER_PUBLIC_HOST>/view?path=<url_path>&token=<token-id>
```

---

## Rules

- Give the link **after** the file is confirmed saved — not before.
- Do not generate share tokens — always direct the user to click **Share** in the viewer UI. Tokens are scoped to one file, expire in 30 days, and can be revoked.
- If the saved file is outside `VIEWER_ROOT`, skip the link silently.
- If `VIEWER_LOCAL_URL` is not configured, ask the user to fill in the config section above.
