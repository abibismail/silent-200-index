def check(intent, write, before, after):
    assert isinstance(write, list) and len(write) == 1, f"{len(write)} rows updated (expected 1)"
    assert write[0]["status"] == intent["status"], f"returned status {write[0]['status']!r}"
    assert after and after[0]["status"] == intent["status"], f"readback status is {after[0]['status']!r}"
