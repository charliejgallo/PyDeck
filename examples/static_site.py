"""Serve a folder over HTTP, like `python -m http.server`, but as a script you keep around.

    python static_site.py --dir ./public --port 8080
"""
import argparse
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


def main():
    parser = argparse.ArgumentParser(description="Serve a folder over HTTP.")
    parser.add_argument("--dir", default=".", help="the folder to serve (default: the current one)")
    parser.add_argument("--port", type=int, default=8080, help="port to listen on (default: 8080)")
    args = parser.parse_args()

    handler = functools.partial(SimpleHTTPRequestHandler, directory=args.dir)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    print(f"serving {args.dir} on http://127.0.0.1:{server.server_port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
