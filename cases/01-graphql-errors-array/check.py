def check(intent, write, before, after):
    assert not write.get("errors"), f"GraphQL errors[]: {write['errors'][0]['message']}"
    assert not ((write.get("data") or {}).get("productUpdate") or {}).get("userErrors"), "userErrors[] not empty"
    assert after["data"]["product"]["title"] == intent["title"], f"readback title is {after['data']['product']['title']!r}"
