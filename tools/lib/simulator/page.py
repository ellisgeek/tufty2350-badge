"""The simulator's web page, for people: `uv run sim serve` and `sim select`.

The simulator is a static site with MicroPython compiled to WebAssembly; it
lazy-loads the badge's files over HTTP. This server hands it the simulated
badge's files (Simulator.image(): the build in place of its demo /system), so
it runs your apps. Saving any file in apps/ reloads the page and re-runs what
was showing; adding or removing one rebuilds system/ first.

The app's console output (print(), tracebacks) is echoed here as well as in
the page, so VS Code's problem matcher can turn tracebacks into problems.

The simulator's page is replaced by page.html and its 3D badge by badge.js
(both next to this file): a flat badge (screen, buttons, case lights) over the
console. Click the buttons, or use the arrow keys, A/B/C and space. The
console's Home button goes back to BadgeOS.
"""

from __future__ import annotations

import json
import queue
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tools.lib.build import assemble, fresh_build
from tools.lib.simulator import HERE, Simulator

DEFAULT_PORT = 8350
LAUNCH_DIR = "/system/.launch/"  # virtual: a stub per app that launch()es it
PAGE = HERE / "page.html"
BADGE = HERE / "badge.js"  # served in place of the 3D badge

# Added to the simulator's page: follow the server's lead (reload on save,
# switch to the selected app), and echo the console output back to the server.
LIVE_RELOAD = """
<script>
(() => {
  const events = new EventSource('/__events');
  events.onmessage = (e) => {
    const target = JSON.parse(e.data).url;
    if (target === location.pathname + location.search) location.reload();
    else location.href = target;
  };
  const out = document.querySelector('#stdout > div');
  if (!out) return;
  let lines = [], timer = null;
  new MutationObserver((changes) => {
    for (const change of changes) for (const node of change.addedNodes) lines.push(node.textContent);
    timer ??= setTimeout(() => {
      fetch('/__log', { method: 'POST', body: lines.join(''), keepalive: true });
      lines = []; timer = null;
    }, 100);
  }).observe(out, { childList: true });
})();
</script>
"""


def describe(url: str) -> str:
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get("file", [""])[0]
    return Path(query).stem if query.startswith(LAUNCH_DIR) else "badge OS (menu)"


def page_url(app: str | None) -> str:
    return f"/?file={urllib.parse.quote(LAUNCH_DIR + app + '.py')}" if app else "/"


class State:
    def __init__(self, sim: Simulator) -> None:
        self.url = page_url(None)
        self.sim = sim
        self.image = sim.image()  # kept current by watch()
        self.listeners: list[queue.Queue[str]] = []
        self.lock = threading.Lock()

    def broadcast(self, url: str | None = None, why: str = "") -> None:
        with self.lock:
            if url:
                self.url = url
            # VS Code's problem matcher clears old tracebacks on this line
            print(f"── running {describe(self.url)}{why}", flush=True)
            for q in self.listeners:
                q.put(self.url)


def watch(state: State) -> None:
    """Poll the build and reload the simulator when anything in it changes,
    rebuilding it first if a file was added to or removed from apps/. Keeps
    state.image, every file on the simulated badge, current for the server."""
    def snapshot() -> dict[str, int]:
        assemble(quiet=True)
        image = state.sim.image()
        stamps = {path: file.stat().st_mtime_ns for path, file in image.items() if path.startswith("/system/")}
        state.image = image
        return stamps
    before = snapshot()
    while True:
        time.sleep(0.4)
        try:
            now = snapshot()
        except FileNotFoundError:  # a file vanished mid-walk (editor save dance)
            continue
        if now != before:
            changed = sorted((now.keys() ^ before.keys()) |
                             {rel for rel in now.keys() & before.keys() if now[rel] != before[rel]})
            time.sleep(0.15)  # let a multi-file save settle
            try:
                before = snapshot()
            except FileNotFoundError:
                before = now
            names = ", ".join(changed[:3])
            state.broadcast(why=f" (changed: {names})" if names else "")


def make_handler(state: State):
    site = state.sim.site

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(site), **kwargs)

        def log_message(self, fmt, *args):  # only report problems
            if args and str(args[1])[:1] in "45":
                sys.stderr.write(f"{self.address_string()} {fmt % args}\n")

        def end_headers(self):
            # Every run must see the files as they are now.
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def send_bytes(self, body: bytes, content_type: str, status=HTTPStatus.OK):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_HEAD(self):
            self.do_GET()

        def do_POST(self):
            if urllib.parse.urlsplit(self.path).path != "/__log":
                return self.send_error(HTTPStatus.NOT_FOUND)
            length = int(self.headers.get("Content-Length") or 0)
            text = self.rfile.read(length).decode(errors="replace")
            sys.stdout.write(text if text.endswith("\n") else text + "\n")
            sys.stdout.flush()
            return self.send_bytes(b"", "text/plain", HTTPStatus.NO_CONTENT)

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            path = urllib.parse.unquote(url.path)
            if path == "/__events":
                return self.events()
            if path == "/__select":
                app = urllib.parse.parse_qs(url.query).get("app", [""])[0] or None
                state.broadcast(page_url(app))
                with state.lock:
                    pages = len(state.listeners)
                # `select` opens a page only if none is following the server.
                return self.send_bytes(f"{state.url}\n{pages}".encode(), "text/plain")
            if path == "/current":
                self.send_response(HTTPStatus.FOUND)
                self.send_header("Location", state.url)
                return self.end_headers()
            if path in ("/", "/index.html"):
                html = PAGE.read_text()
                return self.send_bytes(html.replace("</body>", LIVE_RELOAD + "</body>").encode(),
                                       "text/html; charset=utf-8")
            if path == "/simulator/badge3d.js":
                return self.send_bytes(BADGE.read_bytes(), "text/javascript")
            if path == "/simulator/filesystem.json":
                return self.send_bytes(json.dumps({"files": manifest()}).encode(), "application/json")
            if path.startswith("/simulator/filesystem" + LAUNCH_DIR):
                app = state.sim.app_for(Path(path).stem)
                if app is None:
                    return self.send_error(HTTPStatus.NOT_FOUND)
                return self.send_bytes(state.sim.program(app).encode(), "text/x-python")
            if path.startswith("/simulator/filesystem/"):
                return self.serve_file(path.removeprefix("/simulator/filesystem"))
            return super().do_GET()

        def serve_file(self, badge_path: str):
            target = state.image.get(badge_path)
            try:
                return self.send_bytes(target.read_bytes(), self.guess_type(str(target)))
            except (AttributeError, OSError):  # not in the build, or gone since the last look
                return self.send_error(HTTPStatus.NOT_FOUND)

        def events(self):
            q: queue.Queue[str] = queue.Queue()
            with state.lock:
                state.listeners.append(q)
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            try:
                while True:
                    try:
                        url = q.get(timeout=15)
                        self.wfile.write(f"data: {json.dumps({'url': url})}\n\n".encode())
                    except queue.Empty:
                        self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                with state.lock:
                    state.listeners.remove(q)

    def manifest() -> dict[str, int]:
        """Every file on the simulated badge and its size, for the page."""
        sizes = {}
        for badge_path, file in state.image.items():
            try:
                sizes[badge_path] = file.stat().st_size
            except OSError:  # gone since the last look
                pass
        return sizes

    return Handler


def serve(port: int) -> None:
    print("── starting the simulator server", flush=True)
    assemble()
    state = State(Simulator.fresh())
    threading.Thread(target=watch, args=(state,), daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(state))
    server.daemon_threads = True
    print(f"Serving the simulator on http://127.0.0.1:{port}/current (reloads when system/ changes)",
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def select(target: str, port: int) -> None:
    app = fresh_build().app_for(target) if target else None
    query = urllib.parse.urlencode({"app": app or ""})
    for _ in range(40):  # the server may still be starting
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/__select?{query}", timeout=2) as reply:
                pages = reply.read().decode().partition("\n")[2]
            url = f"http://127.0.0.1:{port}/current"
            print(f"simulator: {app or 'badge OS (menu)'} at {url}")
            if pages == "0":
                # launch.json's serverReadyAction opens the URL on this line.
                print(f"no simulator page open: opening {url}")
            return
        except (urllib.error.URLError, ConnectionError):
            time.sleep(0.25)
    sys.exit(f"no simulator on port {port}: start it with `uv run sim serve`")
