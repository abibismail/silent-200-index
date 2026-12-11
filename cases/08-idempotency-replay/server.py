# Idempotency keyed only on the key: a new request that reuses a key gets the OLD
# response replayed with 200 OK. The new delta is never applied.
import json
from mock import serve

account = {"id": "acct_1", "balance": 0, "credit_ids": []}
idem = {}


def apply_credit(amount):
    cid = f"cr_{len(account['credit_ids']) + 1}"
    account["balance"] += amount
    account["credit_ids"].append(cid)
    return {"id": cid, "object": "credit", "amount": amount, "balance_after": account["balance"]}


# Yesterday: the agent credited 1000 for invoice 881 with key "credit-inv-881".
idem["credit-inv-881"] = apply_credit(1000)


def route(method, path, headers, body):
    if method == "POST" and path == "/v1/accounts/acct_1/credits":
        key = headers.get("Idempotency-Key")
        if key in idem:
            return 200, dict(idem[key]), {"Idempotent-Replayed": "true"}
        resp = apply_credit(json.loads(body)["amount"])
        if key:
            idem[key] = resp
        return 200, resp
    if method == "GET" and path == "/v1/accounts/acct_1":
        return 200, {**account, "credit_ids": list(account["credit_ids"])}
    return 404, {"error": "not found"}


serve(route)
