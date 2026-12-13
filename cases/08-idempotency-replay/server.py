# GATEWAY-DEPENDENT. This mock is a gateway/proxy/homegrown idempotency cache that looks up
# the key ONLY: a different request that reuses a key gets the OLD response with 200 OK.
#
# Stripe does NOT do this. Its idempotency layer "compares incoming parameters to those of the
# original request and errors if they're not the same" (docs.stripe.com/api/idempotent_requests).
# /param-checking/... models that behaviour, so the repro shows both side by side.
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
    if method == "POST" and path.endswith("/v1/accounts/acct_1/credits"):
        key = headers.get("Idempotency-Key")
        if path.startswith("/param-checking/") and key in idem and idem[key]["amount"] != json.loads(body)["amount"]:
            return 400, {"error": {"type": "idempotency_error", "message":
                         "Keys for idempotent requests can only be used with the same parameters they were first used with."}}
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
