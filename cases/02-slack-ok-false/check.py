def check(intent, write, before, after):
    assert write.get("ok") is True, f"ok=false, error={write.get('error')!r}"
    assert write.get("ts"), "no message ts returned"
    assert any(m.get("ts") == write["ts"] for m in after["messages"]), "message not in channel history"
