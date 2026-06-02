import argparse
import datetime
import html
import os
import shutil
import sqlite3
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

try:
    import markdown as _markdown_lib
    MARKDOWN_AVAILABLE = True
except ImportError:
    _markdown_lib = None
    MARKDOWN_AVAILABLE = False

# ---------------------------------------------------------------------------
# Search index (TTL cache, rebuilt every 30s)
# ---------------------------------------------------------------------------
import threading
import time

_index_lock = threading.Lock()
_index_cache = []        # list of dicts: {relpath, name, snippet}
_index_built_at = 0.0
INDEX_TTL = 30           # seconds

def _build_index():
    """Walk ROOT, index filenames + .md full text. Returns list of entry dicts."""
    entries = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        # prune excluded dirs in-place
        dirnames[:] = [d for d in dirnames if d not in EXCLUDED_DIRS and not d.startswith('.')]
        for fname in filenames:
            abs_path = os.path.join(dirpath, fname)
            relpath = os.path.relpath(abs_path, ROOT)
            ext = fname.rsplit('.', 1)[-1].lower() if '.' in fname else ''
            text = fname.lower()   # always index filename
            snippet = ''
            if ext in ('md', 'markdown'):
                try:
                    with open(abs_path, 'r', encoding='utf-8', errors='replace') as f:
                        content = f.read(64 * 1024)   # cap at 64KB
                    text += '\n' + content.lower()
                    # extract first non-empty non-heading line as snippet
                    for line in content.splitlines():
                        stripped = line.strip()
                        if stripped and not stripped.startswith('#'):
                            snippet = stripped[:120]
                            break
                except OSError:
                    pass
            entries.append({'relpath': relpath, 'name': fname, 'text': text, 'snippet': snippet, 'ext': ext})
    return entries

def get_index():
    """Return cached index, rebuilding if stale."""
    global _index_cache, _index_built_at
    now = time.monotonic()
    with _index_lock:
        if now - _index_built_at > INDEX_TTL:
            _index_cache = _build_index()
            _index_built_at = now
        return list(_index_cache)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

parser = argparse.ArgumentParser()
parser.add_argument('--root', default=os.environ.get('REPORT_ROOT', os.path.expanduser('~/projects')))
parser.add_argument('--port', type=int, default=3000)
args = parser.parse_args()
ROOT = os.path.realpath(args.root)
PORT = args.port

EXCLUDED_DIRS = {
    'node_modules', '__pycache__', '.git', '.venv', 'venv',
    '.hermes', '.memory', 'static', 'templates', 'backups', 'logs', 'data',
}

# ---------------------------------------------------------------------------
# Token DB (SQLite)
# ---------------------------------------------------------------------------
DB_PATH = os.path.join(os.path.dirname(os.path.realpath(__file__)), 'data', 'report_viewer.db')
TOKEN_TTL_DAYS = 30
PUBLIC_HOST = ''  # set to your public domain, e.g. 'reports.example.com'

def _db():
    """Open a DB connection. Caller must close."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS tokens (
        id TEXT PRIMARY KEY,
        relpath TEXT NOT NULL,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        revoked INTEGER NOT NULL DEFAULT 0
    )""")
    conn.commit()
    return conn

def token_create(relpath):
    """Create a new 30-day token for relpath. Returns token id string."""
    tid = str(uuid.uuid4())
    now = datetime.datetime.utcnow()
    expires = now + datetime.timedelta(days=TOKEN_TTL_DAYS)
    with _db() as conn:
        conn.execute(
            "INSERT INTO tokens (id, relpath, created_at, expires_at, revoked) VALUES (?,?,?,?,0)",
            (tid, relpath, now.isoformat(), expires.isoformat())
        )
    return tid

def token_revoke(tid):
    """Mark a token revoked."""
    with _db() as conn:
        conn.execute("UPDATE tokens SET revoked=1 WHERE id=?", (tid,))

def token_validate(tid, relpath):
    """Return True if token is valid for relpath and not expired/revoked."""
    conn = _db()
    row = conn.execute(
        "SELECT expires_at, revoked FROM tokens WHERE id=? AND relpath=?",
        (tid, relpath)
    ).fetchone()
    conn.close()
    if not row:
        return False
    if row['revoked']:
        return False
    expires = datetime.datetime.fromisoformat(row['expires_at'])
    return datetime.datetime.utcnow() < expires

def token_list(relpath):
    """Return list of active (non-revoked, non-expired) tokens for relpath."""
    now = datetime.datetime.utcnow().isoformat()
    conn = _db()
    rows = conn.execute(
        "SELECT id, created_at, expires_at FROM tokens WHERE relpath=? AND revoked=0 AND expires_at > ?",
        (relpath, now)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def safe_path(relpath, root):
    clean = relpath.lstrip('/') if relpath else ''
    candidate = os.path.realpath(os.path.join(root, clean))
    root_real = os.path.realpath(root)
    if not candidate.startswith(root_real + os.sep) and candidate != root_real:
        raise ValueError("Path traversal attempt")
    return candidate


def human_size(n):
    if n < 1024:
        return f"{n} B"
    if n < 1024 ** 2:
        return f"{n / 1024:.1f} KB"
    return f"{n / 1024 ** 2:.1f} MB"


def file_icon(name, is_dir):
    if is_dir:
        return "📁"
    ext = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
    return {
        'html': '🌐', 'htm': '🌐',
        'md': '📝', 'markdown': '📝',
        'png': '🖼️', 'jpg': '🖼️', 'jpeg': '🖼️', 'gif': '🖼️', 'svg': '🖼️', 'webp': '🖼️',
        'pdf': '📕',
    }.get(ext, '📄')


def fmt_date(ts):
    dt = datetime.datetime.fromtimestamp(ts)
    return f"{dt.strftime('%b')} {dt.day}, {dt.year}"


def render_page(title, body_html, extra_head=""):
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)} — Report Viewer</title>
  <link rel="stylesheet" href="/assets/style.css">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
  {extra_head}
</head>
<body>
  {body_html}
<script>
(function() {{
  const shell = document.querySelector('.page-shell');
  if (!shell) return;
  const sidebar = document.getElementById('sidebar');
  const toggle = document.getElementById('sidebar-toggle');
  const KEY = 'rv-sidebar';

  // Determine initial state: localStorage overrides page default
  const stored = localStorage.getItem(KEY);
  const pageDefault = shell.dataset.sidebarDefault || 'open';
  const isOpen = stored !== null ? stored === 'open' : pageDefault === 'open';

  function setState(open, save) {{
    shell.classList.toggle('sidebar-open', open);
    shell.classList.toggle('sidebar-closed', !open);
    toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (save) localStorage.setItem(KEY, open ? 'open' : 'closed');
  }}

  toggle.addEventListener('click', () => {{
    const willOpen = shell.classList.contains('sidebar-closed');
    setState(willOpen, true);
  }});

  // Apply initial state without transition flash
  sidebar.style.transition = 'none';
  setState(isOpen, false);
  // Re-enable transition after paint
  requestAnimationFrame(() => {{
    requestAnimationFrame(() => {{ sidebar.style.transition = ''; }});
  }});
}})();
</script>
</body>
</html>"""


def build_breadcrumb(relpath):
    parts = [p for p in relpath.split('/') if p] if relpath else []
    chips = []
    # root chip
    chips.append('<a href="/?path=" class="breadcrumb-chip">~</a>')
    for i, part in enumerate(parts):
        seg_path = '/'.join(parts[:i + 1])
        chips.append('<span class="breadcrumb-sep" aria-hidden="true">/</span>')
        if i == len(parts) - 1:
            chips.append(f'<span class="breadcrumb-chip breadcrumb-current">{html.escape(part)}</span>')
        else:
            chips.append(f'<a href="/?path={urllib.parse.quote(seg_path)}" class="breadcrumb-chip">{html.escape(part)}</a>')
    return '\n'.join(chips)


def rel_to_display(relpath):
    """Show path with ~ prefix for display."""
    if not relpath:
        return '~'
    return '~/' + relpath


def is_public_request(handler):
    """True when request comes in on the public hostname."""
    host = handler.headers.get('Host', '').split(':')[0]
    return host == PUBLIC_HOST


def build_sidebar(current_relpath):
    """Return sidebar HTML: top-level dirs under ROOT."""
    try:
        with os.scandir(ROOT) as scanner:
            entries = sorted(
                [e for e in scanner if e.is_dir(follow_symlinks=False)
                 and e.name not in EXCLUDED_DIRS and not e.name.startswith('.')],
                key=lambda e: e.name.lower()
            )
    except OSError:
        entries = []

    # active = top-level segment of current path
    top = current_relpath.split('/')[0] if current_relpath else ''

    items = []
    for e in entries:
        active_class = ' sidebar-item--active' if e.name == top else ''
        items.append(
            f'<a href="/?path={urllib.parse.quote(e.name)}" '
            f'class="sidebar-item{active_class}">'
            f'<span class="sidebar-icon" aria-hidden="true">📁</span>'
            f'<span class="sidebar-name">{html.escape(e.name)}</span>'
            f'</a>'
        )

    return f'''<nav class="sidebar" id="sidebar" aria-label="Projects">
  <div class="sidebar-inner">
    {"".join(items) if items else '<span class="sidebar-empty">No projects</span>'}
  </div>
</nav>'''


def sidebar_toggle_btn():
    return '<button class="btn-sidebar-toggle" id="sidebar-toggle" aria-label="Toggle sidebar" aria-expanded="true">☰</button>'


def render_search_results(q, results):
    if not results:
        no_results = f'<div class="empty-state">No results for "{html.escape(q)}".</div>'
        return no_results
    items = []
    for r in results[:50]:   # cap display at 50
        relpath = r['relpath']
        name = r['name']
        snippet = r['snippet']
        ext = r['ext']
        if ext in ('html', 'htm', 'md', 'markdown', 'png', 'jpg', 'jpeg', 'gif', 'svg', 'webp', 'pdf'):
            href = f'/view?path={urllib.parse.quote(relpath)}'
        else:
            href = f'/view?path={urllib.parse.quote(relpath)}'
        icon = file_icon(name, False)
        snippet_html = f'<span class="search-snippet">{html.escape(snippet)}</span>' if snippet else ''
        items.append(f'''<li class="search-result">
  <a href="{href}" class="search-result-link">
    <span class="file-icon" aria-hidden="true">{icon}</span>
    <span class="search-result-body">
      <span class="search-result-name">{html.escape(name)}</span>
      <span class="search-result-path">{html.escape(relpath)}</span>
      {snippet_html}
    </span>
  </a>
</li>''')
    return f'<ul class="search-results-list" role="list">{"".join(items)}</ul>'


MIME_TYPES = {
    'html': 'text/html', 'htm': 'text/html',
    'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg',
    'gif': 'image/gif', 'svg': 'image/svg+xml', 'webp': 'image/webp',
    'pdf': 'application/pdf',
    'css': 'text/css',
    'js': 'application/javascript',
    'txt': 'text/plain',
    'md': 'text/plain', 'markdown': 'text/plain',
}


def get_mime(name):
    ext = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
    return MIME_TYPES.get(ext, 'application/octet-stream')


# ---------------------------------------------------------------------------
# Handler
# ---------------------------------------------------------------------------

class ReportHandler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):  # noqa: A002
        print(f"[{self.log_date_time_string()}] {format % args}")

    def send_html(self, code, content):
        data = content.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def error_page(self, code, message):
        body = f'<div class="error-page"><h1>{code}</h1><p>{html.escape(message)}</p><a href="/?path=">Home</a></div>'
        self.send_html(code, render_page(str(code), body))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        route = parsed.path

        if route == '/assets/style.css':
            self.serve_static_css()
        elif route == '/':
            relpath = qs.get('path', [''])[0]
            self.handle_listing(relpath)
        elif route == '/view':
            relpath = qs.get('path', [''])[0]
            self.handle_view(relpath)
        elif route == '/raw':
            relpath = qs.get('path', [''])[0]
            self.handle_raw(relpath)
        elif route == '/search':
            q = qs.get('q', [''])[0].strip()
            self.handle_search(q)
        elif route == '/token/create':
            relpath = qs.get('path', [''])[0]
            self.handle_token_create(relpath)
        elif route == '/token/revoke':
            tid = qs.get('id', [''])[0]
            relpath = qs.get('path', [''])[0]
            self.handle_token_revoke(tid, relpath)
        else:
            self.error_page(404, f"Route not found: {route}")

    def serve_static_css(self):
        css_path = os.path.join(os.path.dirname(os.path.realpath(__file__)), 'assets', 'style.css')
        if not os.path.isfile(css_path):
            self.error_page(404, "style.css not found")
            return
        size = os.path.getsize(css_path)
        self.send_response(200)
        self.send_header('Content-Type', 'text/css; charset=utf-8')
        self.send_header('Content-Length', str(size))
        self.end_headers()
        with open(css_path, 'rb') as f:
            shutil.copyfileobj(f, self.wfile)

    def handle_listing(self, relpath):
        try:
            abs_path = safe_path(relpath, ROOT)
        except ValueError:
            self.error_page(403, "Access denied.")
            return

        if not os.path.isdir(abs_path):
            self.error_page(404, f"Directory not found: {rel_to_display(relpath)}")
            return

        try:
            with os.scandir(abs_path) as scanner:
                entries = list(scanner)
        except OSError as e:
            self.error_page(500, str(e))
            return

        dirs = []
        files = []
        for e in entries:
            if e.is_dir(follow_symlinks=False):
                if e.name not in EXCLUDED_DIRS and not e.name.startswith('.'):
                    dirs.append(e)
            else:
                files.append(e)

        dirs.sort(key=lambda e: e.name.lower())
        files.sort(key=lambda e: e.name.lower())

        items_html = []

        # parent link
        if relpath and relpath != '/':
            parent = '/'.join(relpath.rstrip('/').split('/')[:-1])
            items_html.append(f'''  <li>
    <a href="/?path={urllib.parse.quote(parent)}" class="file-row" data-name="..">
      <span class="file-icon" aria-hidden="true">📂</span>
      <span class="file-name">..</span>
      <span class="file-size"></span>
      <span class="file-date"></span>
    </a>
  </li>''')

        for e in dirs:
            sub = (relpath.rstrip('/') + '/' + e.name).lstrip('/') if relpath else e.name
            stat = None
            try:
                stat = e.stat(follow_symlinks=False)
                date = fmt_date(stat.st_mtime)
            except OSError:
                date = ''
            items_html.append(f'''  <li>
    <a href="/?path={urllib.parse.quote(sub)}" class="file-row" data-name="{html.escape(e.name)}" data-mtime="{int(stat.st_mtime) if stat else 0}">
      <span class="file-icon" aria-hidden="true">📁</span>
      <span class="file-name">{html.escape(e.name)}/</span>
      <span class="file-size">—</span>
      <span class="file-date">{date}</span>
    </a>
  </li>''')

        for e in files:
            sub = (relpath.rstrip('/') + '/' + e.name).lstrip('/') if relpath else e.name
            stat = None
            try:
                stat = e.stat(follow_symlinks=False)
                size = human_size(stat.st_size)
                date = fmt_date(stat.st_mtime)
            except OSError:
                size = ''
                date = ''
            icon = file_icon(e.name, False)
            items_html.append(f'''  <li>
    <a href="/view?path={urllib.parse.quote(sub)}" class="file-row" data-name="{html.escape(e.name)}" data-mtime="{int(stat.st_mtime) if stat else 0}">
      <span class="file-icon" aria-hidden="true">{icon}</span>
      <span class="file-name">{html.escape(e.name)}</span>
      <span class="file-size">{size}</span>
      <span class="file-date">{date}</span>
    </a>
  </li>''')

        list_html = '\n'.join(items_html)
        empty_html = '<div class="empty-state">No files here.</div>' if not dirs and not files else ''
        sidebar_html = build_sidebar(relpath)

        body = f"""<div class="page-shell" data-sidebar-default="open">
{sidebar_html}
<div class="page-main">
<header class="site-header">
  {sidebar_toggle_btn()}
  <div class="header-left">
    <a href="/?path=" class="app-name">Report Viewer</a>
    <nav class="breadcrumb" aria-label="Directory path">
      {build_breadcrumb(relpath)}
    </nav>
  </div>
  <div class="header-right">
    <div class="sort-controls" role="group" aria-label="Sort files">
      <button class="btn-sort active" data-sort="name" data-dir="asc" aria-pressed="true">Name ↑</button>
      <button class="btn-sort" data-sort="date" data-dir="asc" aria-pressed="false">Date</button>
    </div>
    <button class="btn-sort" onclick="location.reload()" aria-label="Refresh file list" title="Refresh">↺</button>
    <form action="/search" method="get" role="search" style="display:contents">
      <input type="search" class="search-input" name="q" placeholder="Search all files…" aria-label="Search all files" id="file-filter">
    </form>
  </div>
</header>
<ul class="file-list" id="file-list" role="list">
{list_html}
</ul>
{empty_html}
<script>
(function() {{
  const list = document.getElementById('file-list');
  const input = document.getElementById('file-filter');
  const sortBtns = document.querySelectorAll('.btn-sort');

  // keep parent (..) row pinned at top — find it once
  const parentLi = list.querySelector('[data-name=".."]')?.closest('li');

  function getRows() {{
    return Array.from(list.querySelectorAll('li:not(.parent-row)'))
      .filter(li => !li.querySelector('[data-name=".."]'));
  }}

  function applySort(key, dir) {{
    const rows = getRows();
    rows.sort((a, b) => {{
      const ra = a.querySelector('[data-name]');
      const rb = b.querySelector('[data-name]');
      let va, vb;
      if (key === 'name') {{
        va = (ra?.dataset.name || '').toLowerCase();
        vb = (rb?.dataset.name || '').toLowerCase();
        // dirs (ending in /) always before files
        const aIsDir = va.endsWith('/');
        const bIsDir = vb.endsWith('/');
        if (aIsDir !== bIsDir) return aIsDir ? -1 : 1;
        return dir === 'asc' ? va.localeCompare(vb) : vb.localeCompare(va);
      }} else {{
        va = parseInt(ra?.dataset.mtime || '0', 10);
        vb = parseInt(rb?.dataset.mtime || '0', 10);
        return dir === 'asc' ? va - vb : vb - va;
      }}
    }});
    // re-append in sorted order (parent stays pinned by not being in rows[])
    rows.forEach(li => list.appendChild(li));
  }}

  function applyFilter(q) {{
    list.querySelectorAll('li').forEach(li => {{
      const row = li.querySelector('[data-name]');
      if (!row || row.dataset.name === '..') return;
      const name = row.dataset.name.toLowerCase();
      li.style.display = name.includes(q) ? '' : 'none';
    }});
  }}

  // Sort button click
  sortBtns.forEach(btn => {{
    btn.addEventListener('click', () => {{
      const key = btn.dataset.sort;
      const wasActive = btn.classList.contains('active');
      const curDir = btn.dataset.dir;
      const newDir = wasActive && curDir === 'asc' ? 'desc' : 'asc';

      sortBtns.forEach(b => {{
        b.classList.remove('active');
        b.setAttribute('aria-pressed', 'false');
        b.textContent = b.dataset.sort === 'name' ? 'Name' : 'Date';
      }});
      btn.classList.add('active');
      btn.setAttribute('aria-pressed', 'true');
      btn.dataset.dir = newDir;
      btn.textContent = (key === 'name' ? 'Name' : 'Date') + (newDir === 'asc' ? ' ↑' : ' ↓');

      applySort(key, newDir);
    }});
  }});

  // Filter input
  input.addEventListener('input', () => {{
    applyFilter(input.value.toLowerCase());
  }});

  // Initial sort: name asc (matches server-side default)
  applySort('name', 'asc');
}})();
</script>
</div>
</div>"""

        title = rel_to_display(relpath)
        self.send_html(200, render_page(title, body))

    def handle_view(self, relpath):
        try:
            abs_path = safe_path(relpath, ROOT)
        except ValueError:
            self.error_page(403, "Access denied.")
            return

        # Public host: require valid token
        if is_public_request(self):
            _qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            tid = _qs.get('token', [''])[0]
            if not token_validate(tid, relpath):
                self.send_html(403, render_page('Access denied', '''
<div style="display:flex;align-items:center;justify-content:center;min-height:100vh;font-family:var(--font-sans)">
  <div style="text-align:center;color:var(--color-muted)">
    <div style="font-size:3rem;margin-bottom:1rem">🔒</div>
    <p style="font-size:1rem">This link has expired or is no longer valid.</p>
  </div>
</div>'''))
                return

        is_public = is_public_request(self)

        if not os.path.isfile(abs_path):
            self.error_page(404, f"File not found: {rel_to_display(relpath)}")
            return

        parent = '/'.join(relpath.rstrip('/').split('/')[:-1])
        ext = relpath.rsplit('.', 1)[-1].lower() if '.' in relpath else ''
        raw_url = f"/raw?path={urllib.parse.quote(relpath)}"
        display_path = rel_to_display(relpath)

        if ext in ('html', 'htm'):
            content_html = f'<iframe class="preview-iframe" src="{raw_url}" title="{html.escape(os.path.basename(relpath))}"></iframe>'
            pdf_js = "iframe.contentWindow.print();"
            content_class = "preview-content preview-content--iframe"
        elif ext in ('md', 'markdown'):
            try:
                with open(abs_path, 'r', encoding='utf-8', errors='replace') as f:
                    content = f.read()
            except OSError as e:
                self.error_page(500, str(e))
                return
            if not MARKDOWN_AVAILABLE:
                self.error_page(500, "Markdown rendering requires the 'markdown' package. Run: pip install markdown")
                return
            html_content = _markdown_lib.markdown(
                content,
                extensions=['tables', 'fenced_code', 'codehilite'],
                extension_configs={'codehilite': {'css_class': 'highlight', 'guess_lang': False}}
            )
            content_html = f'<div class="preview-prose">{html_content}</div>'
            pdf_js = "window.print();"
            content_class = "preview-content"
        elif ext in ('png', 'jpg', 'jpeg', 'gif', 'svg', 'webp'):
            content_html = f'<div class="preview-image-wrap"><img src="{raw_url}" alt="{html.escape(os.path.basename(relpath))}"></div>'
            pdf_js = "window.print();"
            content_class = "preview-content"
        elif ext == 'pdf':
            content_html = f'<iframe class="preview-iframe" src="{raw_url}" title="{html.escape(os.path.basename(relpath))}" type="application/pdf"></iframe>'
            pdf_js = "window.print();"
            content_class = "preview-content preview-content--iframe"
        else:
            try:
                with open(abs_path, 'rb') as f:
                    raw_bytes = f.read(500 * 1024)
            except OSError as e:
                self.error_page(500, str(e))
                return
            try:
                text = raw_bytes.decode('utf-8', errors='replace')
            except Exception:
                text = repr(raw_bytes)
            content_html = f'<pre class="preview-raw">{html.escape(text)}</pre>'
            pdf_js = "window.print();"
            content_class = "preview-content"

        active_tokens = token_list(relpath) if not is_public else []

        share_html = ''
        if not is_public:
            if active_tokens:
                tok = active_tokens[0]
                share_url = f'https://{PUBLIC_HOST}/view?path={urllib.parse.quote(relpath)}&token={tok["id"]}'
                revoke_url = f'/token/revoke?id={tok["id"]}&path={urllib.parse.quote(relpath)}'
                share_html = f'''<div class="action-popover-wrap">
    <button class="btn-action btn-action--shared" onclick="toggleSharePopover()" aria-label="Shared — click to manage" aria-expanded="false" id="share-btn">
      <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M11 2.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zm0 6a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zM2.5 5.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M8.59 6.44l-1.18-.88M8.59 9.56l-1.18.88" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
      Shared
    </button>
    <div class="action-popover" id="share-popover" hidden>
      <input class="popover-url-input" id="share-url" value="{html.escape(share_url)}" readonly aria-label="Share link">
      <button class="popover-btn" onclick="copyShare()" id="copy-btn">Copy link</button>
      <a href="{html.escape(revoke_url)}" class="popover-btn popover-btn--danger">Revoke</a>
    </div>
  </div>'''
            else:
                share_html = f'''<button class="btn-action" onclick="createShare()" aria-label="Share file" id="share-btn">
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M11 2.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zm0 6a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zM2.5 5.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M8.59 6.44l-1.18-.88M8.59 9.56l-1.18.88" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
    Share
  </button>'''

        if is_public:
            pub_body = f"""<div style="display:flex;flex-direction:column;height:100vh">
  <div style="height:40px;border-bottom:1px solid var(--color-border);display:flex;align-items:center;padding:0 16px;font-family:var(--font-sans);font-size:0.875rem;color:var(--color-muted);flex-shrink:0">
    {html.escape(os.path.basename(relpath))}
  </div>
  <div style="flex:1;overflow:{'hidden' if 'preview-iframe' in content_html else 'auto'}">
    {content_html}
  </div>
</div>"""
            self.send_html(200, render_page(os.path.basename(relpath), pub_body))
            return

        sidebar_html = build_sidebar(relpath)

        body = f"""<div class="page-shell" data-sidebar-default="closed">
{sidebar_html}
<div class="page-main">
<header class="preview-header">
  {sidebar_toggle_btn()}
  <a href="/?path={urllib.parse.quote(parent)}" class="back-link" aria-label="Back to directory">← Back</a>
  <span class="preview-path">{html.escape(display_path)}</span>
  <div class="header-right">
    <div class="action-popover-wrap">
      <button class="btn-action" onclick="toggleDownload()" aria-label="Download options" aria-expanded="false" id="dl-btn">
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M8 2v8m0 0-3-3m3 3 3-3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M3 12h10" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
        Download
      </button>
      <div class="action-popover" id="dl-popover" hidden>
        <a href="/raw?path={urllib.parse.quote(relpath)}" download="{html.escape(os.path.basename(relpath))}" class="popover-btn">Save file</a>
        {'<button class="popover-btn" onclick="printReport();closePopovers()">Print to PDF</button>' if ext in ('html','htm','md','markdown') else ''}
      </div>
    </div>
    {share_html}
  </div>
</header>
<main class="{content_class}">
  {content_html}
</main>
<script>
(function() {{
  function closePopovers() {{
    document.querySelectorAll('.action-popover').forEach(p => p.hidden = true);
    document.querySelectorAll('[aria-expanded]').forEach(b => b.setAttribute('aria-expanded','false'));
  }}
  window.closePopovers = closePopovers;

  document.addEventListener('click', function(e) {{
    if (!e.target.closest('.action-popover-wrap')) closePopovers();
  }});
  document.addEventListener('keydown', function(e) {{
    if (e.key === 'Escape') closePopovers();
  }});

  function openPopover(popId, btnId) {{
    const pop = document.getElementById(popId);
    const btn = document.getElementById(btnId);
    if (!pop || !btn) return;
    const open = !pop.hidden;
    closePopovers();
    if (!open) {{
      pop.hidden = false;
      btn.setAttribute('aria-expanded','true');
      const r = btn.getBoundingClientRect();
      pop.style.top = (r.bottom + 4) + 'px';
      pop.style.right = (window.innerWidth - r.right) + 'px';
    }}
  }}

  window.toggleDownload = function() {{ openPopover('dl-popover','dl-btn'); }};
  window.toggleSharePopover = function() {{ openPopover('share-popover','share-btn'); }};

  window.createShare = function() {{
    const btn = document.getElementById('share-btn');
    btn.textContent = 'Sharing…';
    btn.disabled = true;
    fetch('/token/create?path={urllib.parse.quote(relpath)}', {{method:'GET',redirect:'manual'}})
      .then(() => location.reload())
      .catch(() => location.reload());
  }};

  window.copyShare = function() {{
    const el = document.getElementById('share-url');
    const url = el?.value || el?.dataset?.url;
    if (!url) return;
    const btn = document.getElementById('copy-btn');
    const done = () => {{ if (btn) {{ btn.textContent = 'Copied!'; setTimeout(() => btn.textContent = 'Copy link', 2000); }} }};
    if (navigator.clipboard) {{
      navigator.clipboard.writeText(url).then(done);
    }} else {{
      el.select();
      document.execCommand('copy');
      done();
    }};
  }};

  window.printReport = function() {{
    const iframe = document.querySelector('.preview-iframe');
    if (iframe) iframe.contentWindow.print(); else window.print();
  }};
}})();
</script>
</div>
</div>"""

        self.send_html(200, render_page(os.path.basename(relpath), body))

    def handle_token_create(self, relpath):
        if is_public_request(self):
            self.error_page(403, "Access denied.")
            return
        try:
            safe_path(relpath, ROOT)
        except ValueError:
            self.error_page(403, "Access denied.")
            return
        token_create(relpath)
        self.send_response(302)
        self.send_header('Location', f'/view?path={urllib.parse.quote(relpath)}')
        self.end_headers()

    def handle_token_revoke(self, tid, relpath):
        if is_public_request(self):
            self.error_page(403, "Access denied.")
            return
        if tid:
            token_revoke(tid)
        self.send_response(302)
        self.send_header('Location', f'/view?path={urllib.parse.quote(relpath)}')
        self.end_headers()

    def handle_raw(self, relpath):
        try:
            abs_path = safe_path(relpath, ROOT)
        except ValueError:
            self.error_page(403, "Access denied.")
            return

        if not os.path.isfile(abs_path):
            self.error_page(404, f"File not found: {relpath}")
            return

        fname = os.path.basename(relpath)
        mime = get_mime(fname)
        try:
            size = os.path.getsize(abs_path)
            self.send_response(200)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(size))
            self.send_header('Content-Disposition', f'inline; filename="{fname}"')
            self.end_headers()
            with open(abs_path, 'rb') as f:
                shutil.copyfileobj(f, self.wfile)
        except OSError as e:
            self.error_page(500, str(e))

    def handle_search(self, q):
        if not q:
            self.send_html(302, '')   # shouldn't happen but guard
            return
        index = get_index()
        q_lower = q.lower()
        results = [e for e in index if q_lower in e['text']]
        results_html = render_search_results(q, results)
        count = min(len(results), 50)
        total = len(results)
        summary = f'<p class="search-summary">{total} result{"s" if total != 1 else ""} for <strong>{html.escape(q)}</strong></p>'
        sidebar_html = build_sidebar('')

        body = f"""<div class="page-shell" data-sidebar-default="closed">
{sidebar_html}
<div class="page-main">
<header class="site-header">
  {sidebar_toggle_btn()}
  <div class="header-left">
    <a href="/?path=" class="app-name">Report Viewer</a>
    <span class="breadcrumb-sep" aria-hidden="true">/</span>
    <span class="breadcrumb-chip breadcrumb-current">Search</span>
  </div>
  <div class="header-right">
    <form action="/search" method="get" role="search">
      <input type="search" class="search-input" name="q" value="{html.escape(q)}"
             placeholder="Search files…" aria-label="Search files" autofocus>
    </form>
  </div>
</header>
<div class="search-page">
  {summary}
  {results_html}
</div>
</div>
</div>"""
        self.send_html(200, render_page(f'Search: {q}', body))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    server = HTTPServer(('', PORT), ReportHandler)
    print(f"Report Viewer running at http://localhost:{PORT}")
    print(f"Root: {ROOT}")
    server.serve_forever()
