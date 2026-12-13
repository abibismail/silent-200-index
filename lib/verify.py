"""Run a case's 3-line check(intent, write, before, after) against the captured JSON.

Default: exit 0 when the check catches the lie, exit 1 when the repro failed to
reproduce (non-200 write, or the check passed).
With --expect-pass (green control): exit 0 when the check passes on a write that
really landed, exit 1 when it raises a false positive.
"""
import importlib.util
import inspect
import json
import sys
import time
from pathlib import Path

tty = sys.stdout.isatty()
B, D, R, G, X = ("\033[1m", "\033[2m", "\033[31m", "\033[32m", "\033[0m") if tty else ("",) * 5

check_path, work = Path(sys.argv[1]), Path(sys.argv[2])
expect_pass = "--expect-pass" in sys.argv[3:]
spec = importlib.util.spec_from_file_location("check", check_path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def load(name):
    p = work / f"{name}.json"
    if not p.exists():
        return None
    raw = p.read_text(encoding="utf-8")
    try:
        return json.loads(raw)
    except ValueError:
        return raw


status = (work / "write.headers").read_text().splitlines()[0].strip()
if status != "HTTP/1.1 200 OK":
    print(f"{R}repro broken: write returned {status!r}, expected 'HTTP/1.1 200 OK'{X}")
    sys.exit(1)

args = {k: load(k) for k in ("intent", "write", "before", "after")}
body = inspect.getsource(mod.check).splitlines()[1:]
if not expect_pass:
    for line in body:
        print(f"{D}  {line.strip()}{X}")

t0 = time.perf_counter_ns()
try:
    mod.check(**args)
    err = None
except AssertionError as e:
    err = e
us = (time.perf_counter_ns() - t0) / 1000

if expect_pass:
    if err is None:
        print(f"{G}{B}✓ CONTROL PASSED{X}  same check, write landed, no false positive")
        sys.exit(0)
    print(f"{R}{B}✗ FALSE POSITIVE{X}  {err}")
    sys.exit(1)
if err is not None:
    print(f"\n{R}{B}✗ LIE CAUGHT{X}  {err}")
    print(f"{D}  {len(body)}-line readback check · {us:.1f} µs · 0 LLM tokens{X}")
    sys.exit(0)
print(f"\n{G}✓ check passed — the write really landed (repro did NOT reproduce){X}")
sys.exit(1)
