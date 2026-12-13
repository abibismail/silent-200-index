# Slack Web API convention: transport-level 200, application-level {"ok": false}.
import json
from urllib.parse import parse_qs, urlsplit
from mock import serve

history = {"C0DEPLOYS": [], "C0RELEASES": []}
BOT_IS_IN = {"C0RELEASES"}


def route(method, path, headers, body):
    if method == "POST" and path == "/api/chat.postMessage":
        msg = json.loads(body)
        if msg["channel"] in BOT_IS_IN:
            ts = f"1700000000.{len(history[msg['channel']]) + 1:06d}"
            history[msg["channel"]].append({"type": "message", "ts": ts, "text": msg["text"]})
            return 200, {"ok": True, "channel": msg["channel"], "ts": ts}
        # The bot was never invited to the channel.
        return 200, {"ok": False, "error": "not_in_channel"}
    if method == "GET" and urlsplit(path).path == "/api/conversations.history":
        return 200, {"ok": True, "messages": history[parse_qs(urlsplit(path).query)["channel"][0]], "has_more": False}
    return 404, {"ok": False, "error": "unknown_method"}


serve(route)
