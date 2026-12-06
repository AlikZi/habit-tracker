#!/usr/bin/env python3
"""Serve Streak Keeper on localhost, plus the habit JSON store."""

import json
import mimetypes
import os
import re
import sys
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOST = os.environ.get("STREAK_KEEPER_HOST", "127.0.0.1")
PORT = int(os.environ.get("STREAK_KEEPER_PORT", "8787"))


def default_data_dir():
    override = os.environ.get("STREAK_KEEPER_DATA_DIR")
    if override:
        return override
    xdg = os.environ.get("XDG_DATA_HOME")
    base = xdg if xdg else os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "streak-keeper", "data")


DATA_DIR = default_data_dir()
DATA_PATH = os.path.join(DATA_DIR, "data.json")
BAK_PATH = os.path.join(DATA_DIR, "data.json.bak")
MAX_BODY = 1000 * 1000
STORE_VERSION = 1
ID_RE = re.compile(r"^[A-Za-z0-9_\-.~:@+]{1,200}$")
LOCK = threading.Lock()

mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("image/svg+xml", ".svg")


def now_iso():
    dt = datetime.now(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def parse_ts(value):
    if not isinstance(value, str) or not value or len(value) > 40:
        return None
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def empty_store():
    return {"version": STORE_VERSION, "docs": {}, "updatedAt": now_iso()}


def read_store(path):
    with open(path, "r", encoding="utf-8") as handle:
        obj = json.load(handle)
    if not isinstance(obj, dict) or obj.get("version") != STORE_VERSION or not isinstance(obj.get("docs"), dict):
        raise ValueError("bad store")
    return obj


def load_store():
    if os.path.exists(DATA_PATH):
        return read_store(DATA_PATH)
    if os.path.exists(BAK_PATH):
        return read_store(BAK_PATH)
    return empty_store()


def save_store(store):
    os.makedirs(DATA_DIR, mode=0o700, exist_ok=True)
    os.chmod(DATA_DIR, 0o700)
    fd, tmp = tempfile.mkstemp(prefix=".data-", suffix=".tmp", dir=DATA_DIR)
    tmp_path = tmp
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(store, handle, ensure_ascii=False, separators=(",", ":"))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        if os.path.exists(DATA_PATH):
            os.replace(DATA_PATH, BAK_PATH)
            os.chmod(BAK_PATH, 0o600)
        os.replace(tmp, DATA_PATH)
        tmp_path = None
        os.chmod(DATA_PATH, 0o600)
        dir_fd = os.open(DATA_DIR, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def purge_tombstones(store):
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    docs = store["docs"]
    stale = []
    for doc_id, doc in docs.items():
        if not isinstance(doc, dict) or doc.get("deleted") is not True:
            continue
        ts = parse_ts(doc.get("updatedAt"))
        if ts is not None and ts < cutoff:
            stale.append(doc_id)
    for doc_id in stale:
        del docs[doc_id]


def ensure_store():
    os.makedirs(DATA_DIR, mode=0o700, exist_ok=True)
    os.chmod(DATA_DIR, 0o700)
    if not os.path.exists(DATA_PATH) and not os.path.exists(BAK_PATH):
        save_store(empty_store())


def public_docs(store):
    out = {}
    for doc_id, doc in store["docs"].items():
        if not isinstance(doc, dict) or doc.get("deleted") is True:
            continue
        data = doc.get("data")
        if isinstance(data, dict):
            out[doc_id] = data
    return out


def apply_write(store, doc_id, updated, new_doc):
    purge_tombstones(store)
    current = store["docs"].get(doc_id)
    if isinstance(current, dict):
        current_ts = parse_ts(current.get("updatedAt"))
        if current_ts is not None and updated < current_ts:
            return False
        if current.get("deleted") is True and new_doc.get("deleted") is not True:
            return False
    store["docs"][doc_id] = new_doc
    store["updatedAt"] = now_iso()
    return True


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html") or path.endswith(".html"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_GET(self):
        if self.route_path().startswith("/api/"):
            self.handle_api("GET")
            return
        super().do_GET()

    def do_PUT(self):
        self.handle_api("PUT")

    def do_DELETE(self):
        self.handle_api("DELETE")

    def route_path(self):
        return unquote(urlparse(self.path).path)

    def send_json(self, code, obj):
        raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._sent = True
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def read_json(self):
        length = self.headers.get("Content-Length")
        if length is None:
            self.send_json(400, {"ok": False, "error": "bad json"})
            return None
        try:
            size = int(length)
        except ValueError:
            self.send_json(400, {"ok": False, "error": "bad json"})
            return None
        if size < 0 or size > MAX_BODY:
            self.send_json(400, {"ok": False, "error": "body too large"})
            self.close_connection = True
            return None
        raw = self.rfile.read(size)
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_json(400, {"ok": False, "error": "bad json"})
            return None
        if not isinstance(obj, dict):
            self.send_json(400, {"ok": False, "error": "bad json"})
            return None
        return obj

    def doc_id(self):
        path = self.route_path()
        prefix = "/api/docs/"
        if not path.startswith(prefix):
            return None
        doc_id = path[len(prefix):]
        if "/" in doc_id or doc_id in (".", "..") or not ID_RE.fullmatch(doc_id):
            return False
        return doc_id

    def handle_api(self, method):
        self._sent = False
        try:
            self.dispatch_api(method)
        except Exception as exc:
            sys.stderr.write("streak-keeper api error: %s\n" % type(exc).__name__)
            if not self._sent:
                self.send_json(500, {"ok": False, "error": "store"})

    def dispatch_api(self, method):
        path = self.route_path()
        if method == "GET" and path == "/api/health":
            self.send_json(200, {"ok": True, "version": STORE_VERSION})
            return
        if method == "GET" and path == "/api/state":
            with LOCK:
                store = load_store()
            self.send_json(200, {"version": STORE_VERSION, "docs": public_docs(store), "serverTime": now_iso()})
            return
        if path.startswith("/api/docs/") and method in ("PUT", "DELETE"):
            doc_id = self.doc_id()
            if doc_id is False:
                self.send_json(400, {"ok": False, "error": "bad id"})
                return
            if not doc_id:
                self.send_json(404, {"ok": False, "error": "not found"})
                return
            body = self.read_json()
            if body is None:
                return
            updated = parse_ts(body.get("updatedAt"))
            if updated is None:
                self.send_json(400, {"ok": False, "error": "bad updatedAt"})
                return
            if method == "PUT":
                data = body.get("data")
                if not isinstance(data, dict):
                    self.send_json(400, {"ok": False, "error": "bad data"})
                    return
                new_doc = {"data": data, "updatedAt": body["updatedAt"]}
            else:
                new_doc = {"deleted": True, "updatedAt": body["updatedAt"]}
            with LOCK:
                store = load_store()
                if not apply_write(store, doc_id, updated, new_doc):
                    self.send_json(409, {"ok": False, "error": "stale"})
                    return
                save_store(store)
            self.send_json(200, {"ok": True, "updatedAt": body["updatedAt"]})
            return
        if path.startswith("/api/"):
            self.send_json(404, {"ok": False, "error": "not found"})
            return
        self.send_json(405, {"ok": False, "error": "method"})


def main():
    ensure_store()
    handler = partial(Handler, directory=ROOT)
    httpd = ThreadingHTTPServer((HOST, PORT), handler)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
