def check(intent, write, before, after):
    assert write.get("error_count", 0) == 0, f"{write['error_count']} of {len(intent['emails'])} failed: {[e['email_address'] for e in write['errors']]}"
    have = {m["email_address"] for m in after["members"]}
    assert set(intent["emails"]) <= have, f"missing from list: {sorted(set(intent['emails']) - have)}"
