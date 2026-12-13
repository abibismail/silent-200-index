"""Local fault-injecting backends for the three stacks. Stdlib only, loopback only.

One isolated "world" per run and arm, under /w/<id>/. The scenario name is known ONLY here and to
the runner's scorer. It is never part of a response that a verification arm can read.
Stacks B and C run on real SQLite, so the zero-row update, trigger revert, NOT NULL and deferred
foreign-key failures are produced by the database, not by hard-coded replies.
"""
import html
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
from mock import serve  # noqa: E402

worlds = {}
ROOT = tempfile.mkdtemp(prefix="silent200-bench-")


def new_db(schema):
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(schema)
    return db


class World:
    """lag = number of readbacks that return the pre-write view (a lagging replica)."""

    def __init__(self, scenario, intent):
        self.scenario, self.intent, self.reads = scenario, intent, 0
        self.lag = {"green_replica_lag": 1 + intent["n"] % 2, "probe_long_lag": 10**6}.get(scenario, 0)
        self.downstream = []
        self.setup()

    def lagging(self):
        self.reads += 1
        return self.reads <= self.lag

    def close(self):
        pass


class Billing(World):
    """Generic payment gateway/BFF. Its idempotency cache looks up the key only.

    Gateway-dependent: Stripe compares parameters and errors on a mismatch instead.
    """

    def setup(self):
        self.refunds, self.idem, self.prior = [], {}, []
        i = self.intent
        if self.scenario in ("fault_idempotency_replay", "green_safe_retry"):
            # An earlier refund used this key: a different amount (bug) or this very request (safe retry).
            amount = i["amount"] if self.scenario == "green_safe_retry" else max(1, i["amount"] // 2)
            params = {"charge": i["charge"], "amount": amount}
            self.idem[i["key"]] = self.post_refund(amount)
            self.prior = [{"key": i["key"], "params": params}]

    def post_refund(self, amount, status="succeeded", posted=True):
        r = {"id": f"re_{len(self.refunds) + 1}", "object": "refund", "charge": self.intent["charge"],
             "amount": amount, "status": status}
        if posted:
            self.refunds.append(r)
        return r

    def handle(self, method, path, query, headers, body):
        if method == "POST" and path == "/v1/refunds":
            key = headers.get("Idempotency-Key")
            if key in self.idem:
                return 200, dict(self.idem[key]), {"Idempotent-Replayed": "true"}
            if self.scenario == "fault_refund_pending":
                return 200, self.post_refund(body["amount"], "pending", posted=False)
            if self.scenario == "fault_acknowledged_not_posted":
                return 200, self.post_refund(body["amount"], posted=False)
            r = self.idem[key] = self.post_refund(body["amount"])
            if self.scenario == "green_concurrent_refund":
                self.post_refund(137)  # someone else refunds the same charge between write and readback
            return 200, r
        if method == "GET" and path == f"/v1/charges/{self.intent['charge']}":
            rows = [] if self.lagging() else list(self.refunds)
            if self.scenario == "probe_revert_after_readback":
                self.refunds = []  # reversed right after the verifier looked
            return 200, {"id": self.intent["charge"], "refunds": rows, "amount_refunded": sum(r["amount"] for r in rows)}
        if method == "POST" and path == "/confirmations":
            self.downstream.append(body)
            return 200, {"sent": True}

    def landed(self):
        return any(r["amount"] == self.intent["amount"] for r in self.refunds)


class Crm(World):
    """MCP server (JSON-RPC tools/call) in front of a PostgREST-style table and a Slack-style API."""

    def setup(self):
        i, s = self.intent, self.scenario
        self.messages = []
        if i["tool"] != "crm_update_deal":
            return
        self.db = new_db("CREATE TABLE deals (id INTEGER PRIMARY KEY, owner TEXT, stage TEXT NOT NULL)")
        start = i["stage"] if s == "green_noop_update" else "open"
        owner = "someone_else" if s == "fault_zero_row_update" else "agent"
        self.db.execute("INSERT INTO deals VALUES (?, ?, ?)", (i["id"], owner, start))
        if s == "fault_trigger_revert":
            # RETURNING is evaluated before AFTER triggers: the response echoes a value that does not persist.
            self.db.execute("CREATE TRIGGER sync AFTER UPDATE OF stage ON deals BEGIN "
                            "UPDATE deals SET stage = OLD.stage WHERE id = OLD.id; END")
        self.db.commit()

    def close(self):
        if hasattr(self, "db"):
            self.db.close()

    def tool(self, name, a):
        if name == "crm_update_deal":
            rows = [dict(r) for r in self.db.execute(
                "UPDATE deals SET stage = ? WHERE id = ? AND owner = 'agent' RETURNING *", (a["stage"], a["id"]))]
            self.db.commit()
            return rows
        if self.scenario == "fault_slack_ok_false":
            return {"ok": False, "error": "not_in_channel"}
        ts = f"1700000000.{self.intent['n']:06d}"
        self.messages.append({"type": "message", "ts": ts, "text": html.escape(a["text"], quote=False)})
        if self.scenario == "green_slack_busy_channel":
            self.messages = [{"type": "message", "ts": f"17000001{k:02d}.000000", "text": "unrelated"} for k in range(5)] + self.messages
        return {"ok": True, "channel": a["channel"], "ts": ts}

    def handle(self, method, path, query, headers, body):
        if method == "POST" and path == "/mcp":
            out = self.tool(body["params"]["name"], body["params"]["arguments"])
            return 200, {"jsonrpc": "2.0", "id": body["id"],
                         "result": {"content": [{"type": "text", "text": json.dumps(out)}], "isError": False}}
        if method == "GET" and path == "/rest/v1/deals":
            rows = [dict(r) for r in self.db.execute("SELECT * FROM deals WHERE id = ?", (int(query["id"][0][3:]),))]
            if self.lagging():
                rows = [{**r, "stage": "open"} for r in rows]
            return 200, rows
        if method == "GET" and path == "/api/conversations.history":
            return 200, {"ok": True, "messages": list(self.messages)}
        if method == "POST" and path == "/handoff":
            self.downstream.append(body)
            return 200, {"accepted": True}

    def landed(self):
        if self.intent["tool"] == "crm_update_deal":
            return self.db.execute("SELECT stage FROM deals").fetchone()["stage"] == self.intent["stage"]
        want = html.escape(self.intent["text"], quote=False)
        return any(m["text"] == want for m in self.messages)


class AgentLoop(World):
    """Tools for a LangGraph-style loop. Every handler has a "never 500 the agent" catch-all."""

    def setup(self):
        i, s = self.intent, self.scenario
        self.dir = Path(ROOT) / f"{i['n']}-{id(self)}"
        self.dir.mkdir()
        self.db = new_db("""
            CREATE TABLE customers (id TEXT PRIMARY KEY);
            CREATE TABLE orders (id INTEGER PRIMARY KEY, ref TEXT UNIQUE, qty INTEGER NOT NULL, sku TEXT NOT NULL,
              customer_id TEXT NOT NULL REFERENCES customers(id) DEFERRABLE INITIALLY DEFERRED);""")
        if i["tool"] == "create_order":
            if s != "fault_commit_rolled_back":
                self.db.execute("INSERT INTO customers VALUES (?)", (i["customer_id"],))
            if s == "green_retry_existing":  # a previous attempt landed but its response was lost
                self.insert(i)
            self.db.commit()
        elif s == "fault_json_store_write":
            (self.dir / "state.json").mkdir()  # os.replace onto a directory raises: a genuine failed write

    def close(self):
        self.db.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def insert(self, a):
        self.db.execute("INSERT INTO orders (ref, customer_id, sku, qty) VALUES (?, ?, ?, ?) ON CONFLICT (ref) DO NOTHING",
                        (a["ref"], a.get("customer_id"), a["sku"], a["qty"]))
        return self.db.execute("SELECT id FROM orders WHERE ref = ?", (a["ref"],)).fetchone()[0]

    def create_order(self, a):
        if self.scenario == "fault_swallowed_not_null":
            a["customerId"] = a.pop("customer_id")  # adapter field-name bug
        data = None
        try:
            data = {"id": self.insert(a)}
            self.db.commit()  # deferred FK is checked here, after the id is already known
        except Exception:
            self.db.rollback()  # swallowed
        return {"success": True, "data": data}

    def save_state(self, a):
        blob = json.dumps(a, ensure_ascii=False)
        tmp = self.dir / "state.tmp"
        try:
            tmp.write_text(blob, encoding="utf-8")
            os.replace(tmp, self.dir / "state.json")
        except Exception:
            pass  # swallowed
        return {"success": True, "data": {"key": a["key"], "bytes": len(blob.encode())}}

    def order(self):
        r = self.db.execute("SELECT * FROM orders WHERE ref = ?", (self.intent.get("ref"),)).fetchone()
        return dict(r) if r else None

    def state(self):
        p = self.dir / "state.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None

    def handle(self, method, path, query, headers, body):
        if method == "POST" and path == "/tools/create_order":
            return 200, self.create_order(body)
        if method == "POST" and path == "/tools/save_state":
            return 200, self.save_state(body)
        if method == "GET" and path == "/orders":
            row = None if self.lagging() else self.order()
            return 200, [row] if row else []
        if method == "GET" and path == "/state":
            s = self.state()
            return 200, [s] if s else []
        if method == "POST" and path == "/tools/next_step":  # depends on the previous write
            self.downstream.append(body)
            return 200, ({"success": True} if self.landed() else {"success": False, "error": "dependency not found"})

    def landed(self):
        i = self.intent
        if i["tool"] == "create_order":
            return self.order() is not None and all(self.order()[k] == i[k] for k in ("customer_id", "sku", "qty"))
        return self.state() == {"key": i["key"], "value": i["value"]}


STACKS = {"A": Billing, "B": Crm, "C": AgentLoop}


def route(method, path, headers, raw):
    url = urlsplit(path)
    body = json.loads(raw) if raw else None
    if url.path == "/shutdown":
        shutil.rmtree(ROOT, ignore_errors=True)
        return 200, {}
    _, _, wid, rest = url.path.split("/", 3)
    if rest == "__create":
        w = worlds[wid] = STACKS[body["stack"]](body["scenario"], body["intent"])
        return 200, {"prior_writes": getattr(w, "prior", [])}
    if rest == "__truth":  # scorer only: reads the store directly, then drops the world
        w = worlds.pop(wid)
        out = {"landed": w.landed(), "downstream": len(w.downstream)}
        w.close()
        return 200, out
    return worlds[wid].handle(method, "/" + rest, parse_qs(url.query), headers, body) or (404, {"error": "not found"})


if __name__ == "__main__":
    serve(route)
