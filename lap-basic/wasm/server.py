"""Serve this folder on 127.0.0.1 and save what index.html posts to /result.

Usage: python3 server.py [out_folder]   then open http://127.0.0.1:8765/ in Safari
The page reloads itself 5 times; each run is saved as run<N>.json.
The server stops after the 5th run.
"""

import http.server
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE / "results"
OUT.mkdir(parents=True, exist_ok=True)


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(HERE), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_POST(self):
        if self.path != "/result":
            self.send_error(404)
            return
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        run = int(data.get("run", 0))
        (OUT / f"run{run}.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
        self.send_response(204)
        self.end_headers()
        if run >= 5:
            self.server.done = True


http.server.SimpleHTTPRequestHandler.extensions_map[".wasm"] = "application/wasm"
server = http.server.HTTPServer(("127.0.0.1", 8765), Handler)
server.done = False
print("serving on http://127.0.0.1:8765/ , results in", OUT, flush=True)
while not server.done:
    server.handle_request()
print("done", flush=True)
