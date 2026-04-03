import socket
import json
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from collections import deque
import time

event_log             = deque(maxlen=500)
latest_sender_stats   = {}
latest_receiver_stats = {}
lock                  = threading.Lock()

runtime_config      = {"loss": 0.2}
SENDER_CONTROL_PORT = 5003

control_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

def udp_listener():
    sender_sock   = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    receiver_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sender_sock.bind(("localhost", 5001))
    receiver_sock.bind(("localhost", 5002))
    sender_sock.settimeout(0.5)
    receiver_sock.settimeout(0.5)
    print("Dashboard UDP listeners started (ports 5001, 5002)")

    while True:
        for sock_obj, label, stats_target in [
            (sender_sock,   "sender",   latest_sender_stats),
            (receiver_sock, "receiver", latest_receiver_stats),
        ]:
            try:
                data, _ = sock_obj.recvfrom(4096)
                msg = json.loads(data.decode())
                msg["source"] = label
                with lock:
                    event_log.append(msg)
                    if "stats" in msg:
                        stats_target.update(msg["stats"])
            except socket.timeout:
                pass
            except Exception:
                pass

class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        if self.path == "/api/events":
            with lock:
                data = {
                    "events":         list(event_log),
                    "sender_stats":   latest_sender_stats,
                    "receiver_stats": latest_receiver_stats,
                    "config":         runtime_config,
                }
            self._json(data)
        elif self.path == "/" or self.path == "/index.html":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.end_headers()
            with open("dashboard.html", "rb") as f:
                self.wfile.write(f.read())
        elif self.path == "/sample.bmp":
            self.send_response(200)
            self.send_header("Content-Type", "image/bmp")
            self.end_headers()
            try:
                with open("sample.bmp", "rb") as f:
                    self.wfile.write(f.read())
            except Exception: pass
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path == "/api/config":
            length = int(self.headers.get("Content-Length", 0))
            body   = self.rfile.read(length)
            try:
                cfg = json.loads(body.decode())
                with lock:
                    runtime_config.update(cfg)
                control_sock.sendto(
                    json.dumps(cfg).encode(),
                    ("localhost", SENDER_CONTROL_PORT)
                )
                self._json({"ok": True, "config": runtime_config})
            except Exception as e:
                self._json({"ok": False, "error": str(e)}, 400)
        else:
            self.send_response(404)
            self.end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self._cors()
        self.end_headers()

    def _json(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self._cors()
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin",  "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

if __name__ == "__main__":
    t = threading.Thread(target=udp_listener, daemon=True)
    t.start()
    port   = 8080
    server = HTTPServer(("localhost", port), DashboardHandler)
    print("=" * 50)
    print(f"  DASHBOARD  →  http://localhost:{port}")
    print("  Step 1: open browser at the URL above")
    print("  Step 2: python receiver.py")
    print("  Step 3: python sender.py")
    print("=" * 50)
    server.serve_forever()