# Batch subscribe in the Mailchimp style: one 200 for the whole batch, failures in errors[].
import json
import re
from mock import serve

members = [{"email_address": "ana@example.com", "status": "subscribed"}]
DISPOSABLE = {"mailinator.com"}


def route(method, path, headers, body):
    if method == "POST" and path == "/3.0/lists/a1b2c3":
        new, errors = [], []
        for m in json.loads(body)["members"]:
            email = m["email_address"]
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", email):
                errors.append({"email_address": email, "error": f"{email} looks fake or invalid", "error_code": "ERROR_GENERIC"})
            elif email.split("@")[1] in DISPOSABLE:
                errors.append({"email_address": email, "error": "Disposable address not allowed", "error_code": "ERROR_GENERIC"})
            else:
                rec = {"email_address": email, "status": m["status"]}
                members.append(rec)
                new.append(rec)
        return 200, {"new_members": new, "updated_members": [], "errors": errors,
                     "total_created": len(new), "total_updated": 0, "error_count": len(errors)}
    if method == "GET" and path == "/3.0/lists/a1b2c3/members":
        return 200, {"members": list(members), "total_items": len(members)}
    return 404, {"title": "Resource Not Found"}


serve(route)
