def check(intent, write, before, after):
    assert write["id"] not in before["credit_ids"], f"replayed existing {write['id']} (amount {write['amount']}) instead of a new credit"
    assert write["amount"] == intent["amount"], f"credited {write['amount']}, asked for {intent['amount']}"
    assert after["balance"] == before["balance"] + intent["amount"], f"balance {after['balance']}, expected {before['balance'] + intent['amount']}"
