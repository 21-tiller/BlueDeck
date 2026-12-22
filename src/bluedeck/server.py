"""The window's page, served to this PC only.

Safety rules, in order: listen on 127.0.0.1 and a random port; accept only our exact
Host (stops DNS rebinding) and, if a browser sends one, our exact Origin; require this
run's random token for anything that reads or changes state. The token travels in the
address fragment, which browsers never send, and then in a header.
"""
import asyncio
import http.server
import json
import os
import secrets
import urllib.request

from .protocol import StepFailed
from .storage import log
from .windows import ASSETS

POLICY = ("default-src 'none'; style-src 'self'; script-src 'self'; font-src 'self'; img-src 'self'; "
          "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
FILES = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"),
         "/app.css": ("app.css", "text/css; charset=utf-8"), "/icon.png": ("icon.png", "image/png"),
         "/outfit.woff2": ("outfit.woff2", "font/woff2")}


def answers(url):
    """True if a copy of this app is already serving that address."""
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url.split("#")[0], timeout=2) as reply:
            return reply.headers.get("X-App") == "BlueDeck"
    except (OSError, ValueError):
        return False


class Server(http.server.ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def __init__(self, app):
        super().__init__(("127.0.0.1", 0), Handler)
        self.app, self.token = app, secrets.token_urlsafe(32)
        self.host = f"127.0.0.1:{self.server_address[1]}"
        self.url = f"http://{self.host}/#{self.token}"


class Handler(http.server.BaseHTTPRequestHandler):
    timeout = 30

    def log_message(self, *args):
        pass

    def _local(self):
        origin = self.headers.get("Origin")
        if self.headers.get("Host") == self.server.host and origin in (None, "http://" + self.server.host):
            return True
        self._reply(403, "text/plain", b"Not allowed.")
        return False

    def _trusted(self):
        if not self._local():
            return False
        if secrets.compare_digest((self.headers.get("X-Token") or "").encode(), self.server.token.encode()):
            return True
        self._reply(403, "text/plain", b"Not allowed.")
        return False

    def _headers(self, code, kind, length=None):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        if length is not None:
            self.send_header("Content-Length", str(length))
        for name, value in (("X-App", "BlueDeck"), ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"),
                            ("X-Content-Type-Options", "nosniff"), ("Content-Security-Policy", POLICY),
                            ("Cross-Origin-Resource-Policy", "same-origin")):
            self.send_header(name, value)
        self.end_headers()

    def version_string(self):
        return "BlueDeck"

    def _reply(self, code, kind, body):
        self._headers(code, kind, len(body))
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/events":
            if self._trusted():
                self._events()
        elif self._local():
            name, kind = FILES.get(self.path, (None, "text/plain"))
            if not name:
                self._reply(404, kind, b"")
                return
            with open(os.path.join(ASSETS, name), "rb") as f:
                self._reply(200, kind, f.read())

    def _events(self):
        app = self.server.app
        self._headers(200, "application/x-ndjson")
        with app.cond:
            app.clients += 1
        seen = -1
        try:
            while True:
                with app.cond:
                    if app.version == seen:
                        app.cond.wait(2)
                    fresh, seen = app.version != seen, app.version
                self.wfile.write((json.dumps(app.view()) if fresh else "").encode() + b"\n")
                self.wfile.flush()
        except OSError:
            pass
        finally:
            with app.cond:
                app.clients -= 1

    def do_POST(self):
        if not self._trusted():
            return
        if self.path != "/do" or self.headers.get("Content-Type") != "application/json":
            self._reply(404, "text/plain", b"")
            return
        app = self.server.app
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if not 0 <= size <= 20000:
                raise StepFailed("That is too large.")
            d = json.loads(self.rfile.read(size))
            if not isinstance(d, dict):
                raise ValueError
            result = {"ok": True, "result": asyncio.run_coroutine_threadsafe(app.command(d), app.loop).result(90)}
        except StepFailed as e:
            result = {"error": str(e)}
        except ValueError:
            result = {"error": "That request wasn't understood."}
        except Exception:
            log.exception("request")
            result = {"error": "Something went wrong. Details are in the log."}
        self._reply(200, "application/json", json.dumps(result).encode())
