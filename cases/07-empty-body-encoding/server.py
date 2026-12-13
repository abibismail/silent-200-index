# Save endpoint that answers 200 with an empty body, decodes UTF-8 as Latin-1, and
# truncates to a VARCHAR(24) column (MySQL without STRICT mode does this with only a warning).
import json
from mock import log, serve

notes = {}


def route(method, path, headers, body):
    if method == "POST" and path == "/api/notes":
        text = body.decode("latin-1")            # wrong charset assumption
        note = json.loads(text)
        stored = note["body"][:24]               # silent VARCHAR(24) truncation
        notes[note["id"]] = stored
        log(f"Warning 1265: Data truncated for column 'body' ({len(note['body'])} -> 24 chars)")
        return 200, b""                          # "OK", no body
    if method == "POST" and path == "/api/v2/notes":  # fixed endpoint: UTF-8, TEXT column, echoes the row
        note = json.loads(body.decode("utf-8"))
        notes[note["id"]] = note["body"]
        return 200, dict(note)
    if method == "GET" and path.startswith("/api/notes/"):
        nid = path.rsplit("/", 1)[1]
        return (200, {"id": nid, "body": notes[nid]}) if nid in notes else (404, {"error": "not found"})
    return 404, {"error": "not found"}


serve(route)
