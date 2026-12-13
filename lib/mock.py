"""Tiny HTTP/1.1 mock server. A case's server.py defines route() and calls serve(route).

route(method, path, headers, body_bytes) -> (status, body[, extra_headers])
body may be a dict/list (sent as JSON) or bytes/str (sent as-is; b"" = empty body).
The bound port is printed on stdout so repro.sh can find it. Stdlib only.
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def log(msg):
    print(f"[server] {msg}", file=sys.stderr, flush=True)


def serve(route):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True  # headers and body are separate writes; avoids ~40 ms stalls

        def version_string(self):
            return "mock"

        def _handle(self):
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b""
            status, body, *rest = route(self.command, self.path, self.headers, raw)
            extra = rest[0] if rest else {}
            ctype = None
            if isinstance(body, (dict, list)):
                body = json.dumps(body, ensure_ascii=False).encode()
                ctype = "application/json; charset=utf-8"
            elif isinstance(body, str):
                body = body.encode()
                ctype = "text/plain; charset=utf-8"
            self.send_response(status)
            if ctype and body:
                self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in extra.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _handle

        def log_message(self, *args):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    print(srv.server_address[1], flush=True)
    srv.serve_forever()
