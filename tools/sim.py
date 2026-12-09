#!/usr/bin/env python3
"""Run system/ in Pimoroni's Badgeware simulator (the one at try.badgewa.re).

  tools/sim serve [--port N]   serve the simulator at http://127.0.0.1:8350/
  tools/sim select <path>      show an app: a file or folder under apps/<app>/ (or
                               system/apps/<app>/), or anything else for the badge OS (menu)

The simulator is a static site with MicroPython compiled to WebAssembly; it
lazy-loads the badge's files over HTTP. This server hands it system/ (built by
tools/assemble from the stock firmware and apps/) in place of the copy it
ships, so it runs your apps, not the demo ones. Saving any file in apps/
reloads the page and re-runs what was showing; adding or removing one
rebuilds system/ first.

The app's console output (print(), tracebacks) is echoed here as well as in
the page, so VS Code's problem matcher can turn tracebacks into problems.

The simulator is fetched once into .sim/ at the commit pinned below (it tracks
the v3.1 firmware, matching typings/). Its page is replaced by
tools/simulator/page.html and its 3D badge by tools/simulator/badge.js: a flat
badge (screen, buttons, case lights) over the console. Click the buttons, or use the arrow keys, A/B/C
and space. The console's Home button goes back to BadgeOS.
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tools import ROOT, SYSTEM
from tools.assemble import assemble

SIM_DIR = ROOT / ".sim"
SIM_REPO = "https://github.com/pimoroni/badgeware-web-simulator"
SIM_COMMIT = "eb3b3fbf27e6e61635aef5de11ab17e6303e8c20"
DEFAULT_PORT = 8350
LAUNCH_DIR = "/system/.launch/"  # virtual: a stub per app that launch()es it
PAGE = Path(__file__).resolve().parent / "simulator" / "page.html"
BADGE = Path(__file__).resolve().parent / "simulator" / "badge.js"  # served in place of the 3D badge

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


def ensure_simulator() -> Path:
    site = SIM_DIR / "web-simulator"
    head = subprocess.run(["git", "-C", str(site), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    if head == SIM_COMMIT:
        return site
    print(f"fetching the simulator ({SIM_REPO} @ {SIM_COMMIT[:12]})...", flush=True)
    SIM_DIR.mkdir(exist_ok=True)
    (SIM_DIR / ".gitignore").write_text("*\n")
    if not (site / ".git").is_dir():
        subprocess.run(["git", "init", "--quiet", str(site)], check=True)
    subprocess.run(["git", "-C", str(site), "fetch", "--quiet", "--depth", "1", SIM_REPO, SIM_COMMIT], check=True)
    subprocess.run(["git", "-C", str(site), "-c", "advice.detachedHead=false", "checkout", "--quiet", "--force",
                    "FETCH_HEAD"], check=True)
    return site


def describe(url: str) -> str:
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get("file", [""])[0]
    return Path(query).stem if query.startswith(LAUNCH_DIR) else "badge OS (menu)"


def system_files() -> list[Path]:
    """Every file in system/, following the links into apps/ (rglob doesn't),
    leaving out hidden ones."""
    files = []
    for folder, dirs, names in os.walk(SYSTEM, followlinks=True):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        files.extend(Path(folder, n) for n in names if not n.startswith("."))
    return files


def app_for(path: str) -> str | None:
    """The app a path belongs to (apps/<app>/... or system/apps/<app>/...), or
    None for the OS."""
    p = Path(path)
    parts = Path(os.path.abspath(p)).relative_to(ROOT).parts if p.is_absolute() else p.parts
    if parts[:1] == ("system",):
        parts = parts[1:]
    if len(parts) >= 2 and parts[0] == "apps" and (SYSTEM / "apps" / parts[1]).is_dir():
        return parts[1]
    return None


def page_url(app: str | None) -> str:
    return f"/?file={urllib.parse.quote(LAUNCH_DIR + app + '.py')}" if app else "/"


class State:
    def __init__(self) -> None:
        self.url = page_url(None)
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
    """Poll system/ and reload the simulator when anything in it changes,
    rebuilding it first if a file was added to or removed from apps/."""
    def snapshot():
        return {p: p.stat().st_mtime_ns for p in system_files()}
    before = snapshot()
    while True:
        time.sleep(0.4)
        try:
            assemble(quiet=True)
            now = snapshot()
        except FileNotFoundError:  # a file vanished mid-walk (editor save dance)
            continue
        if now != before:
            changed = sorted((now.keys() ^ before.keys()) |
                             {p for p in now.keys() & before.keys() if now[p] != before[p]})
            time.sleep(0.15)  # let a multi-file save settle
            before = snapshot()
            names = ", ".join(str(p.relative_to(ROOT)) for p in changed[:3])
            state.broadcast(why=f" (changed: {names})" if names else "")


def make_handler(site: Path, state: State):
    sim_fs = site / "simulator" / "filesystem"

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
                app = Path(path).stem
                if not (SYSTEM / "apps" / app).is_dir():
                    return self.send_error(HTTPStatus.NOT_FOUND)
                code = f'import sys\nsys.path.insert(0, "/")\nlaunch("/system/apps/{app}")\n'
                return self.send_bytes(code.encode(), "text/x-python")
            if path.startswith("/simulator/filesystem/system/"):
                return self.serve_system(path.removeprefix("/simulator/filesystem/system/"))
            return super().do_GET()

        def serve_system(self, rel: str):
            # normpath, not resolve: our files are symlinks out of system/ into apps/
            target = Path(os.path.normpath(SYSTEM / rel))
            if not target.is_relative_to(SYSTEM) or not target.is_file():
                return self.send_error(HTTPStatus.NOT_FOUND)
            return self.send_bytes(target.read_bytes(), self.guess_type(str(target)))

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
        """The simulator's own firmware files (frozen modules, ROM fonts), with
        its demo /system replaced by ours."""
        files = {}
        for p in sorted(sim_fs.rglob("*")):
            rel = p.relative_to(sim_fs)
            if p.is_file() and rel.parts[0] != "system" and not p.name.startswith("."):
                files[f"/{rel.as_posix()}"] = p.stat().st_size
        for p in sorted(system_files()):
            files[f"/system/{p.relative_to(SYSTEM).as_posix()}"] = p.stat().st_size
        return files

    return Handler


def serve(port: int) -> None:
    print("── starting the simulator server", flush=True)
    assemble()
    site = ensure_simulator()
    state = State()
    threading.Thread(target=watch, args=(state,), daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(site, state))
    server.daemon_threads = True
    print(f"Serving the simulator on http://127.0.0.1:{port}/current (reloads when system/ changes)",
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def select(target: str, port: int) -> None:
    assemble(quiet=True)
    app = app_for(target)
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
    sys.exit(f"no simulator on port {port}: start it with `tools/sim serve`")


def main() -> None:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("serve", parents=[common])
    sel = sub.add_parser("select", parents=[common])
    sel.add_argument("path", nargs="?", default="")
    args = parser.parse_args()
    if args.command == "serve":
        serve(args.port)
    else:
        select(args.path, args.port)


if __name__ == "__main__":
    main()
