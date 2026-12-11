def check(intent, write, before, after):
    assert write.get("status") == "succeeded", f"payment_intent.status={write.get('status')!r}, next_action={write.get('next_action')}"
    assert write.get("last_payment_error") is None, f"last_payment_error: {write['last_payment_error']}"
    assert after["paid"] is True and after["status"] == "paid", f"invoice still {after['status']!r}, paid={after['paid']}"
