def check(intent, write, before, after):
    got = (after or {}).get("body")
    assert got == intent["body"], f"stored {got!r} ≠ sent {intent['body']!r}"
    assert write, "empty 200 body: nothing confirms what was stored"
