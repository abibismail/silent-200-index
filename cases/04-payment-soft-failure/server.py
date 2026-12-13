# Payment confirm that "succeeds" at HTTP level but leaves the money uncollected.
from mock import serve

intent_obj = {"id": "pi_demo_001", "object": "payment_intent", "amount": 4900, "currency": "usd",
              "status": "requires_confirmation", "invoice": "in_demo_001", "last_payment_error": None}
invoice = {"id": "in_demo_001", "status": "open", "paid": False, "amount_due": 4900}


def route(method, path, headers, body):
    if method == "POST" and path == "/v1/payment_intents/pi_demo_001/confirm":
        if b"pm_card_visa" in body:  # no challenge: the charge completes
            intent_obj.update(status="succeeded", next_action=None)
            invoice.update(status="paid", paid=True)
            return 200, dict(intent_obj)
        # Card needs 3-D Secure. Status is not "succeeded"; nothing is charged; HTTP is 200.
        intent_obj.update(status="requires_action",
                          next_action={"type": "use_stripe_sdk"})
        return 200, dict(intent_obj)
    if method == "GET" and path == "/v1/invoices/in_demo_001":
        return 200, dict(invoice)
    return 404, {"error": {"type": "invalid_request_error", "message": "No such resource"}}


serve(route)
