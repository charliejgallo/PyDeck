"""A tiny JSON API, standard library only. PyDeck spots its port and links to it.

    python api_server.py --port 8000
"""
import argparse
import json
import random
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ORDERS = [
    {"id": 1041, "item": "Mechanical keyboard", "status": "shipped"},
    {"id": 1042, "item": "USB-C hub", "status": "packing"},
    {"id": 1043, "item": "27\" monitor", "status": "paid"},
]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 (http.server API)
        routes = {
            "/": {"service": "api_server", "endpoints": ["/api/health", "/api/orders"]},
            "/api/health": {"status": "ok"},
            "/api/orders": ORDERS,
        }
        if self.path not in routes:
            self.send_error(404)
            return
        body = json.dumps(routes[self.path], indent=2).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        millis = random.randint(2, 40)
        print(f"{self.command:<4} {self.path:<14} {args[1]}  {millis:>2} ms", flush=True)


def main():
    parser = argparse.ArgumentParser(description="A tiny JSON API.")
    parser.add_argument("--port", type=int, default=8000, help="port to listen on (default: 8000)")
    parser.add_argument("--host", default="127.0.0.1", help="address to bind (default: 127.0.0.1)")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"api_server ready on http://{args.host}:{server.server_port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
