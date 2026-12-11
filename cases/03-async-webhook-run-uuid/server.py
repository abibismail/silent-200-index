# Workflow webhook in "respond immediately" mode: 200 + runUuid, work happens later and fails.
import json
import threading
import time
import uuid
from mock import log, serve

contact = {"id": 42, "email": "ana@example.com", "stage": "lead"}
runs = {}


def execute(run_id, payload):
    runs[run_id]["status"] = "running"
    time.sleep(0.15)
    runs[run_id].update(status="failed", error="CRM node: 401 Unauthorized (OAuth token expired)")
    log(f"run {run_id} failed: CRM 401, contact {payload['contact_id']} untouched")


def route(method, path, headers, body):
    if method == "POST" and path == "/webhook/sync-crm":
        run_id = str(uuid.uuid4())
        runs[run_id] = {"runUuid": run_id, "status": "queued"}
        threading.Thread(target=execute, args=(run_id, json.loads(body)), daemon=True).start()
        return 200, {"status": "accepted", "runUuid": run_id}
    if method == "GET" and path.startswith("/runs/"):
        run = runs.get(path.split("/")[2])
        return (200, dict(run)) if run else (404, {"error": "no such run"})
    if method == "GET" and path == "/contacts/42":
        return 200, dict(contact)
    return 404, {"error": "not found"}


serve(route)
