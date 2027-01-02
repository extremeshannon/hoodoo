"""Save the guided shop's tile pictures: draws js/guide-3d.js scenes in headless Chromium and writes img/guide/*.jpg.

Run from anywhere: python3 tools/storefront/guide_tiles.py
"""
import base64
import json
import subprocess
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "img" / "guide"
got, done = {}, threading.Event()


class Handler(SimpleHTTPRequestHandler):
    def do_POST(self):
        got.update(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(204)
        self.end_headers()
        done.set()

    def log_message(self, *a):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(ROOT)))
threading.Thread(target=server.serve_forever, daemon=True).start()
browser = subprocess.Popen(["chromium", "--headless=new", "--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--remote-debugging-port=0",
                            f"http://127.0.0.1:{server.server_port}/tools/storefront/guide_tiles.html"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ok = done.wait(120)
browser.terminate()
server.shutdown()
if not ok or "error" in got:
    sys.exit(got.get("error") or "No pictures came back.")
OUT.mkdir(parents=True, exist_ok=True)
for name, url in got.items():
    (OUT / f"{name}.jpg").write_bytes(base64.b64decode(url.split(",", 1)[1]))
print(len(got), "pictures in", OUT)
