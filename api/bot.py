"""Small JSON API for the watchlist. No credentials or raw market data in responses."""
import json
import os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlsplit

from kursraket.watch import DataError, MAX_WATCH, from_csv, scan

LIMIT = 220000


def execute(payload):
    now = datetime.now(timezone.utc)
    if not isinstance(payload, dict):
        raise DataError("BAD_INPUT")
    if set(payload) == {"csv", "market"}:
        results = from_csv(payload["csv"], payload["market"], now)
    elif set(payload) == {"symbols"}:
        results = scan(payload["symbols"], now)
    else:
        raise DataError("BAD_INPUT")
    return {"results": results, "checked": now.isoformat(), "orders": False}


class handler(BaseHTTPRequestHandler):
    def respond(self, code, payload):
        data = json.dumps(payload, allow_nan=False, separators=(",", ":")).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def serve(self, read):
        try:
            self.respond(200, execute(read()))
        except DataError as err:
            self.respond(400, {"error": str(err)})
        except (ValueError, TypeError, RecursionError):
            self.respond(400, {"error": "BAD_INPUT"})
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            self.respond(500, {"error": "INTERNAL"})

    def do_GET(self):
        params = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
        if not params:
            return self.respond(200, {"version": 1, "orders": False, "limit": MAX_WATCH,
                                      "sweden": bool(os.getenv("TWELVE_DATA_API_KEY", "").strip())})
        if set(params) != {"symbol"} or len(params["symbol"]) != 1:
            return self.respond(400, {"error": "BAD_INPUT"})
        self.serve(lambda: {"symbols": params["symbol"]})

    def do_POST(self):
        if self.headers.get_content_type() != "application/json":
            return self.respond(415, {"error": "BAD_INPUT"})
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            return self.respond(403, {"error": "ACCESS"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if not 0 < length <= LIMIT:
            return self.respond(413, {"error": "SIZE"})
        self.serve(lambda: json.loads(self.rfile.read(length).decode("utf-8")))
