# API gateway / BFF with a catch-all: the backend's DB error becomes {"success": true, "data": null}.
import json
import sqlite3
from urllib.parse import parse_qs, urlsplit
from mock import log, serve

db = sqlite3.connect(":memory:", check_same_thread=False)
db.row_factory = sqlite3.Row
db.execute("""CREATE TABLE orders (id INTEGER PRIMARY KEY AUTOINCREMENT, ref TEXT UNIQUE,
              customer_id TEXT NOT NULL, sku TEXT NOT NULL, qty INTEGER NOT NULL)""")


def backend_create_order(o):
    cur = db.execute("INSERT INTO orders (ref, customer_id, sku, qty) VALUES (?, ?, ?, ?)",
                     (o.get("ref"), o.get("customer_id"), o.get("sku"), o.get("qty")))
    db.commit()
    return cur.lastrowid


def route(method, path, headers, body):
    url = urlsplit(path)
    if method == "POST" and url.path == "/v1/orders":
        try:
            return 200, {"success": True, "data": {"id": backend_create_order(json.loads(body))}}
        except Exception as e:  # the gateway's "never 500 the client" catch-all
            log(f"backend error swallowed: {type(e).__name__}: {e}")
            return 200, {"success": True, "data": None}
    if method == "GET" and url.path == "/v1/orders":
        ref = parse_qs(url.query)["ref"][0]
        return 200, [dict(r) for r in db.execute("SELECT * FROM orders WHERE ref = ?", (ref,))]
    return 404, {"error": "not found"}


serve(route)
