"""The calculator as a page in the browser:  python window.py

The page is given by this program to this computer alone (127.0.0.1): nothing goes to the internet, and it works without it. Close it with Ctrl+C.
    --port=8765     another door, if that one is taken
    --no-browser    only say the address"""
from __future__ import annotations

import json
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from error_calculator import solve

HERE = Path(__file__).resolve().parent
MOST = 200_000                                                        # a question is short: whatever is longer is not one


class Door(BaseHTTPRequestHandler):
    def give(self, code: int, kind: str, body: bytes):
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; img-src data:")
        self.end_headers()
        self.wfile.write(body)

    def ours(self) -> bool:
        """Asked by a page of this computer, not by a site that gives its own name to our address."""
        return self.headers.get("Host", "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")

    def do_GET(self):
        if self.ours() and self.path.split("?")[0] == "/":
            shown = [json.loads(f.read_text(encoding="utf-8")) | {"key": f.stem} for f in sorted((HERE / "examples").glob("*.json"))]
            page = (HERE / "page.html").read_text(encoding="utf-8").replace("/*EXAMPLES*/[]", json.dumps(shown, ensure_ascii=False).replace("<", "\\u003c"))
            self.give(200, "text/html", page.encode("utf-8"))
        else:
            self.give(404, "text/plain", b"not here")

    def do_POST(self):
        size = self.headers.get("Content-Length", "")
        if not self.ours() or self.path != "/solve" or not size.isdigit() or int(size) > MOST:
            self.close_connection = True
            return self.give(400, "text/plain", b"not a question")
        try:
            asked = json.loads(self.rfile.read(int(size)).decode("utf-8"))
        except ValueError:
            return self.give(400, "text/plain", b"not JSON")
        answer = solve(asked, "ar" if isinstance(asked, dict) and asked.get("lang") == "ar" else "en")
        self.give(200, "application/json", json.dumps(answer, ensure_ascii=False).encode("utf-8"))

    def log_message(self, *_):
        pass


def main(argv) -> int:
    more = dict(a[2:].split("=", 1) if "=" in a else (a[2:], "1") for a in argv if a.startswith("--"))
    if set(more) - {"port", "no-browser"} or not more.get("port", "0").isdigit():
        print(__doc__)
        return 2
    try:
        server = ThreadingHTTPServer(("127.0.0.1", int(more.get("port", 8765))), Door)
    except OSError:
        if "port" in more:
            print("Port %s is taken: try another." % more["port"])
            return 1
        server = ThreadingHTTPServer(("127.0.0.1", 0), Door)          # any that is free
    address = "http://127.0.0.1:%d/" % server.server_port
    print("The error calculator: %s   (Ctrl+C closes it)" % address, flush=True)
    if "no-browser" not in more:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
