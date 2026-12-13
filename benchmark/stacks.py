"""The three workflows: intent, write, gate, response check, readback check, downstream step.

Checks see only (intent, response, readback). No scenario names, no ground truth, no model calls.
"""
import html
import json


def need(ok, why):
    if not ok:
        raise AssertionError(why)


class BillingRefund:
    """A: n8n-style nodes: webhook -> gateway refund -> customer confirmation."""
    id, name = "A", "Billing & refunds"
    greens = ["green_refund", "green_safe_retry", "green_concurrent_refund", "green_replica_lag"]
    faults = ["fault_idempotency_replay", "fault_refund_pending", "fault_acknowledged_not_posted"]

    def intent(self, rng, n, scenario):
        return {"n": n, "charge": f"ch_{n}", "amount": rng.randint(200, 90000), "refundable": 100000, "key": f"refund-ch_{n}"}

    def gate(self, i, prior):
        need(isinstance(i["amount"], int) and 0 < i["amount"] <= i["refundable"], "amount outside refundable range")
        params = {"charge": i["charge"], "amount": i["amount"]}
        for p in prior:
            need(p["key"] != i["key"] or p["params"] == params, "idempotency key already bound to different parameters")

    def write(self, http, i):
        return http("POST", "/v1/refunds", {"charge": i["charge"], "amount": i["amount"]}, {"Idempotency-Key": i["key"]})

    def check_response(self, i, r):
        need(r.get("status") == "succeeded", f"refund status is {r.get('status')!r}")
        need(r.get("amount") == i["amount"], f"refund amount is {r.get('amount')}, asked for {i['amount']}")

    def readback(self, http, i):
        return http("GET", f"/v1/charges/{i['charge']}")

    def check_readback(self, i, r, after):
        # Match by refund id, not by balance delta: a concurrent refund must not cause a false alarm.
        need(any(x["id"] == r["id"] and x["amount"] == i["amount"] for x in after["refunds"]),
             f"refund {r['id']} not posted, amount_refunded={after['amount_refunded']}")

    def downstream(self, http, i):
        return http("POST", "/confirmations", {"text": f"Your refund of {i['amount']} is complete"})


class CrmWrite:
    """B: MCP tools/call -> PostgREST-style update or Slack-style post."""
    id, name = "B", "CRM & data writes"
    greens = ["green_update", "green_noop_update", "green_replica_lag", "green_slack_post", "green_slack_busy_channel"]
    faults = ["fault_zero_row_update", "fault_slack_ok_false", "fault_trigger_revert"]

    def intent(self, rng, n, scenario):
        if "slack" in scenario:
            return {"n": n, "tool": "slack_post_message", "channel": "C0DEALS", "text": f"Deal #{n} closed & billed ✓ <{rng.randint(1, 999)}>"}
        return {"n": n, "tool": "crm_update_deal", "id": rng.randint(1, 10**6), "stage": rng.choice(["won", "lost", "negotiation"])}

    def gate(self, i, prior):
        if i["tool"] == "crm_update_deal":
            need(isinstance(i["id"], int) and i["id"] > 0, "bad deal id")
            need(i["stage"] in ("open", "won", "lost", "negotiation"), "unknown stage")
        else:
            need(i["channel"].startswith("C") and i["text"], "bad channel or empty text")

    def write(self, http, i):
        args = {k: v for k, v in i.items() if k not in ("n", "tool")}
        rpc = http("POST", "/mcp", {"jsonrpc": "2.0", "id": i["n"], "method": "tools/call", "params": {"name": i["tool"], "arguments": args}})
        return rpc["result"]

    def check_response(self, i, r):
        need(not r.get("isError"), "MCP isError")
        out = json.loads(r["content"][0]["text"])
        if i["tool"] == "crm_update_deal":
            need(len(out) == 1, f"{len(out)} rows updated (expected 1)")
            need(out[0]["stage"] == i["stage"], "returned row has the wrong stage")
        else:
            need(out.get("ok") is True and out.get("ts"), f"ok={out.get('ok')}, error={out.get('error')!r}")

    def readback(self, http, i):
        if i["tool"] == "crm_update_deal":
            return http("GET", f"/rest/v1/deals?id=eq.{i['id']}")
        return http("GET", f"/api/conversations.history?channel={i['channel']}")

    def check_readback(self, i, r, after):
        if i["tool"] == "crm_update_deal":
            need(len(after) == 1 and after[0]["stage"] == i["stage"], f"stored stage is {after[0]['stage'] if after else None!r}")
        else:
            ts = json.loads(r["content"][0]["text"])["ts"]
            need(any(m["ts"] == ts and html.unescape(m["text"]) == i["text"] for m in after["messages"]), "message not in history")

    def downstream(self, http, i):
        return http("POST", "/handoff", {"done": i["n"]})


class AgentLoop:
    """C: LangGraph-style loop: act -> (verify) -> next step. The policy is scripted; no model is called."""
    id, name = "C", "Multi-step agent loops"
    greens = ["green_create", "green_retry_existing", "green_replica_lag", "green_save_state"]
    faults = ["fault_swallowed_not_null", "fault_commit_rolled_back", "fault_json_store_write"]

    def intent(self, rng, n, scenario):
        if scenario in ("green_save_state", "fault_json_store_write"):
            return {"n": n, "tool": "save_state", "key": f"run-{n}", "value": {"step": rng.randint(1, 9), "note": "café ✓"}}
        return {"n": n, "tool": "create_order", "ref": f"ext-{n}", "customer_id": f"cus_{n}", "sku": f"SKU-{rng.randint(1, 99)}", "qty": rng.randint(1, 20)}

    def gate(self, i, prior):
        if i["tool"] == "create_order":
            need(all(i.get(k) for k in ("ref", "customer_id", "sku")) and i["qty"] > 0, "missing order field")
        else:
            need(i["key"] and i["value"] is not None, "missing key or value")

    def write(self, http, i):
        return http("POST", f"/tools/{i['tool']}", {k: v for k, v in i.items() if k not in ("n", "tool")})

    def check_response(self, i, r):
        need(r.get("success") is True and r.get("data"), f"success={r.get('success')} but data={r.get('data')}")

    def readback(self, http, i):
        return http("GET", f"/orders?ref={i['ref']}" if i["tool"] == "create_order" else "/state")

    def check_readback(self, i, r, after):
        keys = ("customer_id", "sku", "qty") if i["tool"] == "create_order" else ("key", "value")
        need(len(after) == 1, f"{len(after)} records found (expected 1)")
        need(all(after[0][k] == i[k] for k in keys), "stored record differs from intent")

    def downstream(self, http, i):
        return http("POST", "/tools/next_step", {"after": i["n"]})


STACKS = [BillingRefund(), CrmWrite(), AgentLoop()]
