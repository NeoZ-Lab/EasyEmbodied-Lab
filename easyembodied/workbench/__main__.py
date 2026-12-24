"""Two read-only simulation entry points. Bind a local workbench or export a recorded lesson."""
from __future__ import annotations

import argparse
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from urllib.parse import urlsplit

from .lab import Lab, STATIC
from .packages import Downloads
from ..records import encode

HERE = Path(__file__).parent


def page(recording=None):
    """Keep an exported lesson independent of the Python server and optional WebGL assets."""
    data = encode(recording).replace("<", r"\u003c")
    return (HERE / "board.html").read_text(encoding="utf-8").replace(
        "__STYLE__", (HERE / "board.css").read_text(encoding="utf-8")).replace(
        "__LOGIC__", (HERE / "board.js").read_text(encoding="utf-8")).replace("__RUNS__", data)


def export(lab, path):
    catalog = lab.catalog()
    catalog["packs"] = {}
    if catalog.get("lessons"):
        from . import lessons
        catalog["lessons"] = lessons.links(lessons.pages(catalog["study"], path))
    examples = {**catalog["initial"], **catalog.get("examples", {})}
    runs = {key: lab.run(params) for key, params in examples.items()}
    for row in runs.values():
        for side in row["sides"]:
            for frame in side["frames"]:
                frame.pop("pose", None)
    html = page({"catalog": catalog, "runs": runs})
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as file:
        file.write(html)


def handler(lab, downloads=None, vla=None):
    guard = threading.Lock()
    index = page().encode()
    downloads = downloads or Downloads()
    catalog = encode(dict(lab.catalog(), packages=downloads.index, live_vla=vla is not None)).encode()
    vla_guard = threading.Lock()

    class Local(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(15)

        def _reply(self, body, kind="application/json", status=200, packed=False):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            if kind == "application/zip":
                name = urlsplit(self.path).path.rsplit("/", 1)[-1]
                self.send_header("Content-Disposition", f'attachment; filename="{name}"')
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            if packed or (kind != "application/zip" and "gzip" in self.headers.get("Accept-Encoding", "") and len(body) > 2048):
                self.send_header("Content-Encoding", "gzip")
                if not packed:
                    body = gzip.compress(body, compresslevel=2)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _local(self):
            host = self.headers.get("Host", "")
            origin = self.headers.get("Origin")
            return (host.split(":")[0] in {"localhost", "127.0.0.1"} and
                    (not origin or origin == f"http://{host}"))

        def do_GET(self):
            if not self._local():
                return self.send_error(403)
            path = urlsplit(self.path).path
            if path == "/":
                return self._reply(index, "text/html; charset=utf-8")
            if path in {"/" + name for name in lab.pages}:
                return self._reply(lab.pages[path[1:]], "text/html; charset=utf-8")
            if path.startswith("/packages/"):
                name = path[len("/packages/"):]
                if name not in downloads.index:
                    return self.send_error(404)
                try:
                    body = downloads.read(name)
                except (ValueError, OSError):
                    return self.send_error(409)
                return self._reply(body, "application/zip")
            if vla and path == "/live-vla.html":
                return self._reply(vla.page(), "text/html; charset=utf-8")
            if path == "/api/catalog":
                return self._reply(catalog)
            if path == "/viewer.js":
                return self._reply((STATIC / "viewer.js").read_bytes(), "text/javascript")
            if lab.geometry and path.startswith("/vendor/") and path.endswith(".js"):
                file = (lab.vendor / path[8:]).resolve()
                if file.is_relative_to(lab.vendor.resolve()) and file.is_file():
                    return self._reply(file.read_bytes(), "text/javascript")
            if path in {"/pack/" + k for k in lab.geometry}:
                asset = lab.packs / (path[6:] + ".bin.gz")
                return self._reply(asset.read_bytes(), "application/octet-stream", packed=True)
            return self.send_error(404)

        def do_POST(self):
            if not self._local() or self.headers.get_content_type() != "application/json":
                return self.send_error(403)
            probe = vla is not None and self.path == "/api/vla"
            if not probe and self.path != "/api/run":
                return self.send_error(404)
            length = self.headers.get("Content-Length", "")
            if not (length.isdigit() and 0 < len(length) <= 4 and 0 < int(length) <= 2048):
                return self.send_error(413)
            try:
                obj = json.loads(self.rfile.read(int(length)))
            except (ValueError, RecursionError):
                return self._reply(b'{"error":"Invalid JSON"}', status=400)
            if probe:
                if not isinstance(obj, dict):
                    return self._reply(b'{"error":"Expected a JSON object."}', status=400)
                if not vla_guard.acquire(blocking=False):
                    return self._reply(b'{"error":"A model request is already running."}', status=503)
                try:
                    self.connection.settimeout(240)
                    result = encode(vla.run(obj)).encode()
                except (KeyError, TypeError, ValueError, OverflowError):
                    return self._reply(b'{"error":"Unsupported probe inputs."}', status=400)
                except (RuntimeError, ImportError, OSError):
                    return self._reply(b'{"error":"Local model unavailable."}', status=503)
                finally:
                    vla_guard.release()
                return self._reply(result)
            if not guard.acquire(timeout=20):
                return self._reply(b'{"error":"Another simulation is running."}', status=503)
            try:
                result = encode(lab.run(obj)).encode()
            except (KeyError, TypeError, ValueError, OverflowError):
                return self._reply(b'{"error":"Unsupported experiment settings."}', status=400)
            finally:
                guard.release()
            return self._reply(result)

    return Local


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--piano", type=Path, help="Training root with compact/ and optionally act/")
    p.add_argument("--panda", type=Path, help="Directory containing the frozen Panda JSON models")
    p.add_argument("--ppo", type=Path, help="Optional PPO actors for the frozen GRU at seed 17")
    p.add_argument("--gate", type=Path, help="Optional frozen JEPA query gate")
    p.add_argument("--plan", type=Path, help="Optional precomputed routing tables, no API calls")
    p.add_argument("--study", type=Path, help="Measured results. Can be opened without either simulator.")
    p.add_argument("--port", type=int, default=7877)
    p.add_argument("--vla", type=Path, help="Optional saved observations for live CPU SmolVLA queries")
    p.add_argument("--packages", type=Path, help="Serve only allowlisted ZIPs in this trusted local folder")
    p.add_argument("--export", type=Path, help="New HTML file for replay instead of starting a server")
    opts = p.parse_args(argv)
    if opts.ppo and not opts.piano:
        p.error("--ppo requires --piano")
    if opts.plan and not opts.gate:
        p.error("--plan requires --gate")
    if opts.gate and not opts.panda:
        p.error("--gate requires --panda")
    if not 1 <= opts.port <= 65535:
        p.error("Choose a valid TCP port")
    try:
        lab = Lab(piano=opts.piano, panda=opts.panda, gate=opts.gate, study=opts.study, plan=opts.plan, ppo=opts.ppo)
        if opts.export:
            export(lab, opts.export)
            print(opts.export)
            return
        vla = None
        if opts.vla:
            from ..vla_live import Session
            vla = Session(opts.vla)
        try:
            local = handler(lab, Downloads(opts.packages), vla)
            with ThreadingHTTPServer(("127.0.0.1", opts.port), local) as server:
                print(f"EasyEmbodied Lab · Author ZZH · http://127.0.0.1:{opts.port}/", flush=True)
                server.serve_forever()
        finally:
            if vla:
                vla.close()
    except KeyboardInterrupt:
        pass
    except (ValueError, OSError, RuntimeError) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
