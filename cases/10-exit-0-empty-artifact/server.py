# Agent tool runner: runs a CLI, reports its exit code, returns 200.
import json
import os
import subprocess
from pathlib import Path
from mock import log, serve

HERE = Path(__file__).resolve().parent


def route(method, path, headers, body):
    if method == "POST" and path == "/tools/run":
        out = json.loads(body)["output"]
        proc = subprocess.run(["bash", str(HERE / "export-report.sh"), out],
                              env={"PATH": os.environ["PATH"]},  # sandboxed env: REPORT_DB dropped
                              capture_output=True, text=True)
        log("export stderr (discarded by runner): " + proc.stderr.strip().splitlines()[-1])
        return 200, {"tool": "export_report", "exit_code": proc.returncode, "artifact": out, "stdout": proc.stdout}
    return 404, {"error": "not found"}


serve(route)
