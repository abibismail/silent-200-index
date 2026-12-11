# Slack Web API convention: transport-level 200, application-level {"ok": false}.
from mock import serve

history = {"C0DEPLOYS": []}


def route(method, path, headers, body):
    if method == "POST" and path == "/api/chat.postMessage":
        # The bot was never invited to the channel.
        return 200, {"ok": False, "error": "not_in_channel"}
    if method == "GET" and path.startswith("/api/conversations.history?channel=C0DEPLOYS"):
        return 200, {"ok": True, "messages": history["C0DEPLOYS"], "has_more": False}
    return 404, {"ok": False, "error": "unknown_method"}


serve(route)
