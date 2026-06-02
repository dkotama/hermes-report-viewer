# Hermes Report Viewer

A self-hosted, read-only file browser and preview tool for Hermes-generated reports. Browse and render HTML, Markdown, and PDF files from any browser — no upload, no write access, no auth required.

## Why

Hermes generates comprehensive analysis reports and research documents across many project folders. Opening each one manually or asking Hermes to re-render them is slow. This viewer hosts everything in one place: navigate the folder tree, click a file, it renders.

## Strengths

- **Zero friction** — one URL, one click to any report. No setup per file.
- **Faithful rendering** — HTML files open in a sandboxed iframe (full fidelity), Markdown is rendered with GitHub-style typography, PDFs open inline.
- **Minimal footprint** — single Python file, stdlib + one pip package (`markdown`). No build step, <50 MB RAM, starts in under a second.
- **Hosted inside the Hermes folder tree** — browse your actual project directories. Nothing needs to be moved or copied.
- **Secure sharing tokens** — generate a time-limited link for any file. Share a specific report without exposing the rest of the folder tree.
- **Clean interface** — GitHub Light palette, content-first layout. The UI disappears; the report is the product.

## Setup

### 1. Requirements

```bash
pip install markdown flask
```

### 2. Watch a Hermes folder

Point the viewer at your Hermes project root:

```bash
REPORT_ROOT=/path/to/hermes/projects python3 app.py
```

Or set a permanent default by editing `app.py`:

```python
ROOT_DIR = "/path/to/hermes/projects"
```

The viewer serves that directory tree read-only. It auto-reflects new files — no restart needed.

### 3. Run as a service (auto-start on boot)

```bash
sudo cp report-viewer.service /etc/systemd/system/
sudo systemctl enable --now report-viewer
```

Check status:

```bash
sudo systemctl status report-viewer
```

### 4. Sharing reports

#### Sharing tokens (built-in)

Every file has a **Share** button. Clicking it generates a signed, time-limited token (30-day TTL) that grants read access to that specific file only — nothing else in the tree is exposed.

```
http://<your-host>/view?path=reports/analysis.html&token=<token-id>
```

Tokens are stored in a local SQLite DB and can be revoked at any time from the same Share popover. Anyone who receives the link can view the report without logging in.

#### Tunnel setup (for sharing outside your local network)

To make token links reachable from outside, expose the viewer via a tunnel:

**Tailscale (recommended — stays within your private network):**

1. Install Tailscale on the host machine (`https://tailscale.com/download`).
2. Start the viewer (default port: 3002).
3. Share your Tailscale IP — teammates on the same Tailscale network access `http://<tailscale-ip>:3002` directly, no public exposure.

**ngrok (quick public link):**

```bash
ngrok http 3002
```

Set `PUBLIC_HOST` in `app.py` to the generated ngrok domain so that share token URLs resolve correctly:

```python
PUBLIC_HOST = "abc123.ngrok-free.app"
```

> **Security note:** The viewer is read-only by design. Still, token links expose the linked file to anyone who has the URL — use Tailscale ACLs or ngrok's password protection for sensitive reports.

## Usage

| Action | How |
|--------|-----|
| Browse folders | Click any directory row |
| Open a report | Click any file — renders in full viewport |
| Navigate back | Browser back button |
| Filter files | Type in the search box (top-right) |
| Share a file | Open the file → click **Share** → copy the token link |
| Revoke a share | Open the file → click **Shared** → Revoke |

## File support

| Type | Rendering |
|------|-----------|
| `.html` | Sandboxed iframe — full fidelity |
| `.md` | GitHub-style rendered HTML |
| `.pdf` | Inline browser PDF viewer |
| Images | Centered, full-width |
| Other | Raw text (`<pre>`) |

## Hermes skill

`SKILL.md` teaches Hermes to automatically surface a viewer link after saving any report. Install it once:

```bash
mkdir -p ~/.hermes/skills/report-viewer
cp SKILL.md ~/.hermes/skills/report-viewer/SKILL.md
```

Or, to keep the skill local to this project, place it in the project-local discovery path:

```bash
mkdir -p .hermes/skills/report-viewer
cp SKILL.md .hermes/skills/report-viewer/SKILL.md
```

Then fill in the three config values at the top of the file:

```
VIEWER_LOCAL_URL = http://localhost:3002   # your viewer's address
VIEWER_PUBLIC_HOST =                       # optional: public domain for token links
VIEWER_ROOT = /path/to/hermes/projects    # must match --root / REPORT_ROOT
```

After that, whenever Hermes saves an `.html`, `.md`, or `.pdf` under the configured root, it will append:

> View: `http://localhost:3002/view?path=<relpath>`
> To share externally: open the link → click **Share** → copy the 30-day token link.

The `path` parameter is the file's path relative to `VIEWER_ROOT`, URL-encoded — for example a file at `projects/signals/analysis.html` becomes `?path=signals%2Fanalysis.html`.

## Project structure

```
report-viewer/
├── app.py          # entire server — Flask routes + rendering logic
├── assets/
│   └── style.css   # GitHub Light design system
├── data/           # local DB (visit history, bookmarks)
├── tests/
└── CLAUDE.md
```
