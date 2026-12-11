def check(intent, write, before, after):
    assert write.get("data"), f"success={write.get('success')} but data={write.get('data')}"
    assert len(after) == 1, f"{len(after)} orders found with ref {intent['ref']!r}"
    assert after[0]["qty"] == intent["qty"] and after[0]["sku"] == intent["sku"], f"stored {after[0]}"
