def check(intent, write, before, after):
    assert write.get("runUuid"), "no run id to follow"
    assert after["run"]["status"] == "succeeded", f"run {after['run']['status']}: {after['run'].get('error')}"
    assert after["contact"]["stage"] == intent["stage"], f"contact stage is {after['contact']['stage']!r}"
