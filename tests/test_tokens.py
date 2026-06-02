"""
Tests for share token expiration, revocation, and reshare.
Run: python3 -m pytest tests/test_tokens.py -v
"""
import datetime
import os
import sqlite3
import sys
import tempfile
import pytest

# ---------------------------------------------------------------------------
# Bootstrap: import only the token functions without triggering argparse
# ---------------------------------------------------------------------------
# Patch sys.argv so argparse in app.py doesn't choke on pytest args
sys.argv = ['app.py']
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# Use a temp DB for tests
_tmp = tempfile.NamedTemporaryFile(suffix='.db', delete=False)
_tmp.close()

import app as _app
_app.DB_PATH = _tmp.name  # redirect DB to temp file


def setup_function():
    """Ensure table exists and clear tokens before each test."""
    conn = _app._db()  # creates table if not exists
    conn.execute("DELETE FROM tokens")
    conn.commit()
    conn.close()


def setup_module():
    """Create the table once before any tests run."""
    conn = _app._db()
    conn.close()


def teardown_module():
    try:
        os.unlink(_tmp.name)
    except OSError:
        pass


RELPATH = "project/report.html"


# ---------------------------------------------------------------------------
# Basic create / validate
# ---------------------------------------------------------------------------

def test_valid_token_accepted():
    tid = _app.token_create(RELPATH)
    assert _app.token_validate(tid, RELPATH) is True


def test_wrong_relpath_rejected():
    tid = _app.token_create(RELPATH)
    assert _app.token_validate(tid, "other/file.html") is False


def test_unknown_token_rejected():
    assert _app.token_validate("00000000-0000-0000-0000-000000000000", RELPATH) is False


# ---------------------------------------------------------------------------
# Expiration
# ---------------------------------------------------------------------------

def test_expired_token_rejected():
    tid = _app.token_create(RELPATH)
    conn = _app._db()
    past = (datetime.datetime.utcnow() - datetime.timedelta(days=1)).isoformat()
    conn.execute("UPDATE tokens SET expires_at=? WHERE id=?", (past, tid))
    conn.commit()
    conn.close()
    assert _app.token_validate(tid, RELPATH) is False


def test_fresh_token_expires_in_30_days():
    tid = _app.token_create(RELPATH)
    conn = _app._db()
    row = conn.execute("SELECT expires_at FROM tokens WHERE id=?", (tid,)).fetchone()
    conn.close()
    expires = datetime.datetime.fromisoformat(row['expires_at'])
    assert expires > datetime.datetime.utcnow() + datetime.timedelta(days=29)


# ---------------------------------------------------------------------------
# Revocation
# ---------------------------------------------------------------------------

def test_revoked_token_rejected():
    tid = _app.token_create(RELPATH)
    assert _app.token_validate(tid, RELPATH) is True
    _app.token_revoke(tid)
    assert _app.token_validate(tid, RELPATH) is False


def test_revoked_token_not_in_active_list():
    tid = _app.token_create(RELPATH)
    _app.token_revoke(tid)
    active = _app.token_list(RELPATH)
    assert not any(t['id'] == tid for t in active)


# ---------------------------------------------------------------------------
# Reshare (new token after revoke)
# ---------------------------------------------------------------------------

def test_reshare_new_token_works():
    tid_old = _app.token_create(RELPATH)
    _app.token_revoke(tid_old)
    tid_new = _app.token_create(RELPATH)
    assert tid_new != tid_old
    assert _app.token_validate(tid_new, RELPATH) is True


def test_reshare_old_token_stays_revoked():
    tid_old = _app.token_create(RELPATH)
    _app.token_revoke(tid_old)
    _app.token_create(RELPATH)  # reshare
    assert _app.token_validate(tid_old, RELPATH) is False


def test_token_list_shows_only_active():
    tid1 = _app.token_create(RELPATH)
    tid2 = _app.token_create(RELPATH)
    _app.token_revoke(tid1)
    active_ids = [t['id'] for t in _app.token_list(RELPATH)]
    assert tid1 not in active_ids
    assert tid2 in active_ids


def test_token_list_excludes_expired():
    tid = _app.token_create(RELPATH)
    conn = _app._db()
    past = (datetime.datetime.utcnow() - datetime.timedelta(hours=1)).isoformat()
    conn.execute("UPDATE tokens SET expires_at=? WHERE id=?", (past, tid))
    conn.commit()
    conn.close()
    active_ids = [t['id'] for t in _app.token_list(RELPATH)]
    assert tid not in active_ids
