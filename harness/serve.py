"""Serves ~/winvm/bundle on 127.0.0.1:8088 (GET) and takes results on 127.0.0.1:8089 (PUT, one fixed name).
Loopback only: reachable from this box and, through QEMU's user network, from the VM as 10.0.2.2."""
import http.server, threading, functools, os
from pathlib import Path
B = Path.home() / "winvm/bundle"; R = Path.home() / "winvm/results"; R.mkdir(exist_ok=True)
class Put(http.server.BaseHTTPRequestHandler):
    def do_PUT(self):
        if self.path != "/results.zip": self.send_response(403); self.end_headers(); return
        n = int(self.headers["Content-Length"]); data = self.rfile.read(n)
        (R / "results.zip").write_bytes(data); self.send_response(200); self.end_headers()
g = http.server.ThreadingHTTPServer(("127.0.0.1", 8088), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(B)))
p = http.server.ThreadingHTTPServer(("127.0.0.1", 8089), Put)
threading.Thread(target=p.serve_forever, daemon=True).start(); g.serve_forever()
