# PostgREST/Supabase-style PATCH. Row-level security turns an expired token into
# "matches zero rows": 200 OK with an empty array, nothing updated. Real SQLite underneath.
import json
import sqlite3
from urllib.parse import parse_qs, urlsplit
from mock import serve

db = sqlite3.connect(":memory:", check_same_thread=False)
db.row_factory = sqlite3.Row
db.execute("CREATE TABLE tasks (id INTEGER PRIMARY KEY, owner TEXT NOT NULL, status TEXT NOT NULL)")
db.execute("INSERT INTO tasks VALUES (7, 'user_123', 'open')")
db.commit()

# Expired JWTs aren't in here, so they resolve to the anonymous role.
TOKENS = {"Bearer valid-user-123": "user_123", "Bearer service-role": "*"}


def route(method, path, headers, body):
    url = urlsplit(path)
    if url.path != "/rest/v1/tasks":
        return 404, {"message": "not found"}
    task_id = int(parse_qs(url.query)["id"][0].removeprefix("eq."))
    uid = TOKENS.get(headers.get("Authorization", ""), "anon")
    rls = "(owner = :uid OR :uid = '*')"
    if method == "PATCH":
        status = json.loads(body)["status"]
        ids = [r["id"] for r in db.execute(f"SELECT id FROM tasks WHERE id = :id AND {rls}", {"id": task_id, "uid": uid})]
        db.executemany("UPDATE tasks SET status = ? WHERE id = ?", [(status, i) for i in ids])
        db.commit()
        rows = [dict(r) for i in ids for r in db.execute("SELECT * FROM tasks WHERE id = ?", (i,))]
        return 200, rows, {"Content-Range": f"*/{len(rows)}" if rows else "*/0"}
    if method == "GET":
        return 200, [dict(r) for r in db.execute(f"SELECT * FROM tasks WHERE id = :id AND {rls}", {"id": task_id, "uid": uid})]
    return 405, {"message": "method not allowed"}


serve(route)
