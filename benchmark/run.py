#!/usr/bin/env python3
"""Controlled fault-injection benchmark: trust-200 vs response-only checks vs gate + readback.

  python3 benchmark/run.py [--runs 1000] [--seed 200] [--fault-rate 0.5] [--blind-retries 3] [--out DIR]

Local and offline: stdlib Python, loopback HTTP, no API keys, no model calls.
"""
import argparse
import http.client
import json
import math
import os
import platform
import random
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cost  # noqa: E402
import ed25519  # noqa: E402
import receipt  # noqa: E402
from stacks import STACKS  # noqa: E402

LABEL = "Controlled fault-injection benchmark on local workflow harnesses. NOT live customer telemetry."
TAG = "controlled fault injection, local harness"
ARMS = ["trust_200", "response_only", "gate_readback"]
ARM_NAMES = {"trust_200": "Trust HTTP 200", "response_only": "Response-only check", "gate_readback": "Gate + readback"}
BACKOFF_S = [0, 0.002, 0.004, 0.008]  # readback attempts: 4
PROBES = ["probe_revert_after_readback", "probe_long_lag"]
PROBE_RUNS = 25


class Client:
    def __init__(self, port):
        self.conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)

    def call(self, method, path, body=None, headers=None):
        raw = None if body is None else json.dumps(body, ensure_ascii=False).encode()
        self.conn.request(method, path, raw, {"Content-Type": "application/json", **(headers or {})})
        r = self.conn.getresponse()
        data = r.read()
        if r.status != 200:  # every scenario here must be a 200; anything else is a harness bug
            raise RuntimeError(f"{method} {path} -> {r.status} {data[:200]!r}")
        return json.loads(data)


def split(runs, fault_rate):
    """(faults, greens), always summing to runs. Halves round up; round() would go to the nearest even number."""
    faults = math.floor(runs * fault_rate + 0.5)
    return faults, runs - faults


def plan(runs, fault_rate, seed):
    """Exact fault count, split evenly over stacks and scenarios, then shuffled."""
    out, total_faults = [], split(runs, fault_rate)[0]
    for s_i, stack in enumerate(STACKS):
        n = runs // 3 + (s_i < runs % 3)
        faults = total_faults // 3 + (s_i < total_faults % 3)
        out += [(stack, stack.faults[k % len(stack.faults)]) for k in range(faults)]
        out += [(stack, stack.greens[k % len(stack.greens)]) for k in range(n - faults)]
    random.Random(seed).shuffle(out)
    return out


def run_arm(client, arm, stack, scenario, intent, wid, opts, key=None):
    base = f"/w/{wid}"
    prior = client.call("POST", f"{base}/__create", {"stack": stack.id, "scenario": scenario, "intent": intent})["prior_writes"]
    r = {"arm": arm, "stack": stack.id, "scenario": scenario, "flagged_by": None, "reason": None,
         "readback_calls": 0, "readback_ms": [], "wasted_turns": 0}

    def call(method, path, body=None, headers=None):
        return client.call(method, base + path, body, headers)

    eval_ns, resp, after = 0, None, None

    def check(step, fn, *a):
        nonlocal eval_ns
        t = time.perf_counter_ns()
        try:
            fn(*a)
            ok = True
        except AssertionError as e:
            ok, r["flagged_by"], r["reason"] = False, step, str(e)
        eval_ns += time.perf_counter_ns() - t
        if ok:
            r["flagged_by"] = r["reason"] = None
        return ok

    go = arm != "gate_readback" or check("gate", stack.gate, intent, prior)
    if go:
        resp = stack.write(call, intent)  # HTTP 200 is enforced by Client.call
        go = arm == "trust_200" or check("response", stack.check_response, intent, resp)
    if go and arm == "gate_readback":
        t_verify = time.perf_counter_ns()
        for pause in BACKOFF_S:
            time.sleep(pause)
            t = time.perf_counter_ns()
            after = stack.readback(call, intent)
            r["readback_ms"].append((time.perf_counter_ns() - t) / 1e6)
            r["readback_calls"] += 1
            go = check("readback", stack.check_readback, intent, resp, after)
            if go:
                break
        r["readback_total_ms"] = (time.perf_counter_ns() - t_verify) / 1e6
    r["reported_success"] = go

    if go:  # the next step acts on "success"
        d = stack.downstream(call, intent)
        if stack.id == "C" and not d["success"]:
            r["wasted_turns"] = 1
            for _ in range(opts.blind_retries):
                stack.downstream(call, intent)
                r["wasted_turns"] += 1
            stack.readback(call, intent)  # the loop finally re-checks state
            r["wasted_turns"] += 1

    if arm == "gate_readback":
        r["eval_us"] = eval_ns / 1000
        t = time.perf_counter_ns()
        r["receipt"] = receipt.issue(*key, f"run-{wid}", stack.id, "VERIFIED" if go else "FLAGGED",
                                     r["reason"] or "readback matches intent",
                                     {"intent": intent, "response": resp, "readback": after})
        r["sign_ms"] = (time.perf_counter_ns() - t) / 1e6
    truth = client.call("GET", f"{base}/__truth")
    r["landed"], r["acted_downstream"] = truth["landed"], truth["downstream"] > 0
    return r


def pct(values, q):
    v = sorted(values)
    return v[max(0, -(-len(v) * q // 100) - 1)] if v else None  # nearest rank


def lat(values):
    return {"n": len(values), "p50": round(pct(values, 50), 3), "p95": round(pct(values, 95), 3)} if values else None


def summarize(rows):
    bad, good = [r for r in rows if not r["landed"]], [r for r in rows if r["landed"]]
    false_ok = sum(r["reported_success"] for r in bad)
    false_alarm = sum(not r["reported_success"] for r in good)
    return {
        "runs": len(rows), "injected_faults": len(bad), "green_controls": len(good),
        "false_success": false_ok, "false_success_pct": round(100 * false_ok / len(bad), 2) if bad else None,
        "caught": len(bad) - false_ok, "catch_rate_pct": round(100 * (len(bad) - false_ok) / len(bad), 2) if bad else None,
        "false_positives": false_alarm, "false_positive_pct": round(100 * false_alarm / len(good), 2) if good else None,
        "wrong_downstream_actions": sum(r["acted_downstream"] for r in bad),
        "wasted_loop_turns": sum(r["wasted_turns"] for r in rows),
        "added_readback_calls": sum(r["readback_calls"] for r in rows),
        "caught_by": dict(Counter(r["flagged_by"] for r in bad if not r["reported_success"])),
    }


def assert_split(overall, by_stack, faults, greens):
    """Refuse to publish results whose counts differ from the requested split, in any arm or stack total."""
    for arm in ARMS:
        for scope, parts in (("overall", [overall[arm]]), ("by_stack", [s[arm] for s in by_stack.values()])):
            got = tuple(sum(p[k] for p in parts) for k in ("injected_faults", "green_controls", "runs"))
            if got != (faults, greens, faults + greens):
                raise RuntimeError(f"harness bug: {scope}/{arm} counted {got}, expected {(faults, greens, faults + greens)}")


def table(header, rows):
    return "\n".join("| " + " | ".join(map(str, r)) + " |" for r in [header, ["---"] * len(header), *rows])


def frac(n, d):
    return f"{n}/{d} ({100 * n / d:.1f}%)" if d else "n/a"


def markdown(res):
    o, L, c = res["overall"], res["latency"], res["config"]
    arms = [o[a] for a in ARMS]
    n_f = len(res["fault_shapes"])
    blind = [s for s, x in res["fault_shapes"].items() if x["response_only_caught"] == 0]
    p1, p2 = (res["boundary_probes"][p] for p in PROBES)
    a = res["cost_model"]["assumptions"]
    big = [r["llm_response_only"][m]["total_usd"] for r, m in ((res["cost_model"]["rows"][0], "Claude Sonnet 5.5"), (res["cost_model"]["rows"][-1], "Claude Opus 5.5"))]
    extra = "".join(f" {flag} {c[k]}" for flag, k, d in (("--fault-rate", "fault_rate", 0.5), ("--blind-retries", "blind_retries", 3)) if c[k] != d)
    blind_spots = f"## Known blind spots of gate + readback ({TAG})\n\n" + table(["Boundary probe", "Result", "What it means"], [
        ["State reverted after the readback", f"**Missed {p1['reported_success']}/{p1['runs']}**", "A readback proves state at the moment it was read. Later reversions need a later check."],
        ["Replication lag longer than the polling window", f"**False alarm {p2['flagged']}/{p2['runs']}**", "The write landed but was flagged. Read from the primary, or poll longer than your worst lag."],
    ]) + f"\n\nBoth are architectural limits. They ran as separate probes and are **not** in the {c['runs']:,} runs or the percentages below."
    receipt_note = f"""## Sample receipt (benchmark harness, not production)

[`sample_receipt.json`](sample_receipt.json) was signed by this local harness with a throwaway key. It is **not** a receipt from the audital.ai production API. Verify it from the repo root:

```bash
{receipt.VERIFY_COMMAND}
```

A valid signature shows the receipt was not altered after signing. It does not prove who signed it."""
    out = [f"# Silent-200 benchmark: {c['runs']:,} controlled fault-injection runs, 3 local workflow harnesses", f"> **{LABEL}**", f"{c['injected_faults']:,} injected faults + {c['green_controls']:,} green controls = {c['runs']:,} runs, each replayed through all three arms.", blind_spots, f"## Reliability ({TAG})", table(
        ["Metric", *ARM_NAMES.values()], [
            ["Injected silent 200s reported as success", *(frac(x["false_success"], x["injected_faults"]) for x in arms)],
            ["Injected silent 200s caught", *(frac(x["caught"], x["injected_faults"]) for x in arms)],
            ["False positives on green controls", *(frac(x["false_positives"], x["green_controls"]) for x in arms)],
            ["Wrong downstream actions taken", *(x["wrong_downstream_actions"] for x in arms)],
            ["Wasted loop turns (Stack C, scripted)", *(x["wasted_loop_turns"] for x in arms)],
            ["Added readback requests", *(x["added_readback_calls"] for x in arms)],
            ["LLM tokens used by the check", 0, 0, 0]]),
        f"## Silent failures reported as success, by stack ({TAG})", table(
            ["Stack", "Faults / greens", *ARM_NAMES.values(), "Gate + readback false positives"],
            [[f"{s.id} · {s.name}", "{injected_faults} / {green_controls}".format(**res["by_stack"][s.id]["trust_200"]),
              *(res["by_stack"][s.id][arm]["false_success"] for arm in ARMS), res["by_stack"][s.id]["gate_readback"]["false_positives"]]
             for s in STACKS]),
        f"## Latency of the gate + readback arm ({TAG}, this machine)", table(["Measure", "p50", "p95"], [
            ["Check evaluation", f"{L['evaluation_us']['p50']:.1f} µs", f"{L['evaluation_us']['p95']:.1f} µs"],
            ["One local readback request", f"{L['readback_request_ms']['p50']:.2f} ms", f"{L['readback_request_ms']['p95']:.2f} ms"],
            ["Readback incl. polling", f"{L['readback_total_ms']['p50']:.2f} ms", f"{L['readback_total_ms']['p95']:.2f} ms"],
            ["Ed25519 receipt signing (pure Python)", f"{L['receipt_signing_ms']['p50']:.2f} ms", f"{L['receipt_signing_ms']['p95']:.2f} ms"]]),
        "Loopback only. A real readback costs one network round trip to your system, and a hosted verifier adds its own.",
        "## Monthly cost (arithmetic model, not measurement or customer spend)", table(
            ["Writes/mo", *(f"{m}<br>(${p[0]:.2f} in / ${p[1]:.2f} out per 1M)" for m, p in cost.LLM_PRICES.items()), "Audital flat tier"],
            [[f"{r['writes_per_month']:,}", *(f"${x['total_usd']:,.2f}" for x in r["llm_response_only"].values()),
              f"${r['audital']['usd']:,} {r['audital']['tier']}"] for r in res["cost_model"]["rows"]]),
        f"""- LLM columns price a check that sees only the response. **No model was run**: each is assigned the stand-in's {frac(o['response_only']['false_success'], o['response_only']['injected_faults'])} miss rate.
- LLM rates are Anthropic first-party list prices without caching or batch discounts. Source: {cost.LLM_PRICE_SOURCE}.
- Assumed: {a['check_input_tokens']:,} input + {a['check_output_tokens']} output tokens per check, {a['silent_failure_rate']:.0%} silent-failure rate (illustrative), {res['cost_model']['turns_per_missed_failure']:g} wasted turns per missed failure (from Stack C's scripted policy) at {a['turn_input_tokens']:,} + {a['turn_output_tokens']} tokens. Token counts are held equal across models, although tokenizers differ.
- Audital counts 2 runs per verified write (gate + readback), so 150k writes needs Scale, not Growth. Source: {cost.AUDITAL_SOURCE}.
- **Scope: current frontier models only.** Smaller models are not priced here. They cost less, and a small-model check can cost less than the Audital flat tier.
- **The case for readback is coverage, not price.** A check that sees only the response cannot detect {len(blind)} of these {n_f} fault shapes, whatever the model: {frac(o['response_only']['false_success'], o['response_only']['injected_faults'])} of the injected faults in this mix. In Stack C, each missed fault also triggers the scripted retry loop counted above.
- A larger model does not remove that gap. Claude Sonnet 5.5 and Claude Opus 5.5 model at ${big[0]:,.0f} to ${big[1]:,.0f}/mo across these volumes. Any of these models could catch the same faults if it were also given a readback.
- Gate + readback caught {frac(o['gate_readback']['caught'], o['gate_readback']['injected_faults'])} of the tested shapes with 0 LLM tokens and a check that evaluates in microseconds. The readback itself is an extra request, at network speed.
- The same checks self-hosted, as in this repo, have no licence fee. Your own API, hosting and engineering costs are excluded everywhere.""",
        "## Operating shift (qualitative, not measured)", table(["", "Trust 200 / manual", "Gate + readback"], [
            ["How a silent failure surfaces", "Later, from a customer or a broken next step", "At the write, before the next step runs"],
            ["What the next step acts on", "A status code", "State read back from the system of record"],
            ["Evidence", "Logs saying 200", "Signed receipt whose integrity anyone can check offline"],
            ["What you take on", "Manual re-checks", "One check per write type, plus added reads"]]),
        receipt_note, "## What this does not show", f"""- Trusting 200 misses 100% **by construction**: every injected fault returns 200. The {c['fault_rate']:.0%} fault rate is a test setting, not how often this happens in production.
- The {o['trust_200']['injected_faults']} faults are repetitions of {n_f} shapes the checks were written for, so 100% is coverage of those shapes, not a prediction for unknown ones.
- The response-only arm is a deterministic stand-in. No LLM was run. A model that is also given a readback could catch these too. Its catch rate depends on the fault mix: {n_f - len(blind)} of {n_f} shapes are visible in the response.
- This runs the open pattern locally. It does not call or measure Audital's hosted service.""",
        f"Reproduce: `python3 benchmark/run.py --runs {c['runs']} --seed {c['seed']}{extra}` · Python {c['python']} · {c['platform']}"]
    return "\n\n".join(out) + "\n"


def terminal(res):
    o, L = res["overall"], res["latency"]
    tty = sys.stdout.isatty()
    B, Y, G, X = ("\033[1m", "\033[33m", "\033[32m", "\033[0m") if tty else ("",) * 4
    lines = [f"{B}Silent-200 benchmark · {res['config']['runs']:,} runs · 3 stacks{X}", f"{Y}{LABEL}{X}",
             f"{res['config']['injected_faults']:,} injected faults + {res['config']['green_controls']:,} green controls = {res['config']['runs']:,} runs", "",
             f"{B}{'':34}{'Trust 200':>15}{'Response-only':>16}{'Gate+readback':>16}{X}"]

    def row(label, f):
        lines.append(f"{label:34}" + "".join(f"{f(o[a]):>{w}}" for a, w in zip(ARMS, (15, 16, 16))))
    row("Silent failures called success", lambda x: f"{x['false_success']}/{x['injected_faults']}")
    row("Catch rate", lambda x: f"{x['catch_rate_pct']}%")
    row("False positives on greens", lambda x: f"{x['false_positives']}/{x['green_controls']}")
    row("Wrong downstream actions", lambda x: x["wrong_downstream_actions"])
    row("Wasted loop turns (Stack C)", lambda x: x["wasted_loop_turns"])
    row("Added readback requests", lambda x: x["added_readback_calls"])
    lines += ["", f"Check eval   p50 {L['evaluation_us']['p50']:.1f} µs · p95 {L['evaluation_us']['p95']:.1f} µs · 0 LLM tokens",
              f"Readback     p50 {L['readback_request_ms']['p50']:.2f} ms · p95 {L['readback_request_ms']['p95']:.2f} ms (loopback)",
              f"{G}Receipts     {res['receipts']['verified']}/{res['receipts']['issued']} Ed25519 signatures verified offline{X}", "",
              f"{B}{'Modelled $/mo':16}" + "".join(f"{m.replace('Claude ', ''):>13}" for m in cost.LLM_PRICES) + f"{'Audital':>18}{X}"]
    for r in res["cost_model"]["rows"]:
        lines.append(f"{r['writes_per_month']:>9,} writes" + "".join(f"{'$' + format(x['total_usd'], ',.0f'):>13}" for x in r["llm_response_only"].values())
                     + f"{'$' + format(r['audital']['usd'], ',') + ' ' + r['audital']['tier']:>18}")
    lines.append("LLM columns are modelled, not run. They check the response only, so they share its blind spots.")
    p1, p2 = (res["boundary_probes"][p] for p in PROBES)
    lines += ["", f"{Y}Known blind spots (separate probes): reverted after readback, missed {p1['reported_success']}/{p1['runs']}; "
              f"lag beyond polling, false alarm {p2['flagged']}/{p2['runs']}{X}"]
    return "\n".join(lines)


def positive_int(text):
    if not re.fullmatch(r"[0-9]+", text) or int(text) == 0:  # int() alone accepts "1_000", "+5" and " 5 "
        raise argparse.ArgumentTypeError(f"expected a positive whole number, got {text!r}")
    return int(text)


def fraction(text):
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not 0 < value < 1:  # also rejects nan
        raise argparse.ArgumentTypeError(f"expected a number between 0 and 1, got {text!r}")
    return value


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    ap.add_argument("--runs", type=positive_int, default=1000)
    ap.add_argument("--seed", type=positive_int, default=200)
    ap.add_argument("--fault-rate", type=fraction, default=0.5)
    ap.add_argument("--blind-retries", type=int, default=3, help="scripted Stack C retries after a missed failure")
    ap.add_argument("--out", type=Path, default=HERE / "results")
    opts = ap.parse_args()
    faults, greens = split(opts.runs, opts.fault_rate)
    if faults < 9 or greens < 18 or opts.blind_retries < 0:
        ap.error(f"need at least 9 faults, 18 greens (so every scenario runs) and --blind-retries >= 0; got {faults} faults, {greens} greens")
    try:
        opts.out.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        ap.error(f"cannot create --out: {e}")

    seed = os.urandom(32)  # throwaway signing key: never written to disk
    key = (seed, ed25519.public_key(seed))
    srv = subprocess.Popen([sys.executable, str(HERE / "server.py")], stdout=subprocess.PIPE, text=True)
    client = None
    try:
        client = Client(int(srv.stdout.readline()))
        rng = random.Random(opts.seed)
        rows = []
        # Warm-up: one pass over every scenario, discarded.
        for k, (stack, sc) in enumerate((s, x) for s in STACKS for x in s.greens + s.faults):
            for arm in ARMS:
                run_arm(client, arm, stack, sc, stack.intent(rng, k, sc), f"warm{k}-{arm}", opts, key)
        rng = random.Random(opts.seed)
        for n, (stack, sc) in enumerate(plan(opts.runs, opts.fault_rate, opts.seed), 1):
            intent = stack.intent(rng, n, sc)
            for arm in ARMS:  # paired: same intent and scenario, fresh isolated state per arm
                r = run_arm(client, arm, stack, sc, intent, f"{n}-{arm}", opts, key)
                # A gate block prevents the write, so "landed" is False there as well.
                if r["landed"] == sc.startswith("fault_"):
                    raise RuntimeError(f"harness bug: {sc} ended with landed={r['landed']}")
                rows.append(r)
            if sys.stderr.isatty() and n % 25 == 0:
                print(f"\r{n}/{opts.runs} runs", end="", file=sys.stderr)
        if sys.stderr.isatty():
            print("\r" + " " * 24 + "\r", end="", file=sys.stderr)
        probes = {}
        for p in PROBES:
            rs = [run_arm(client, "gate_readback", STACKS[0], p, STACKS[0].intent(rng, n, p), f"{p}{n}", opts, key) for n in range(PROBE_RUNS)]
            probes[p] = {"runs": PROBE_RUNS, "reported_success": sum(r["reported_success"] for r in rs),
                         "flagged": sum(not r["reported_success"] for r in rs), "landed": sum(r["landed"] for r in rs)}
    finally:
        try:
            if client:
                client.call("POST", "/shutdown", {})
        except Exception:
            pass
        if client:
            client.conn.close()
        srv.terminate()
        srv.wait()
        srv.stdout.close()

    by_arm, by_stack = defaultdict(list), defaultdict(lambda: defaultdict(list))
    for r in rows:
        by_arm[r["arm"]].append(r)
        by_stack[r["stack"]][r["arm"]].append(r)
    gated = by_arm["gate_readback"]
    overall = {a: summarize(by_arm[a]) for a in ARMS}
    stacks = {s: {a: summarize(v[a]) for a in ARMS} for s, v in sorted(by_stack.items())}
    assert_split(overall, stacks, faults, greens)
    shapes = {}
    for s in STACKS:
        for f in s.faults:
            hit = {a: [r for r in by_stack[s.id][a] if r["scenario"] == f] for a in ARMS}
            shapes[f] = {"stack": s.id, "runs": len(hit["trust_200"]),
                         "response_only_caught": sum(not r["reported_success"] for r in hit["response_only"]),
                         "gate_readback_caught": sum(not r["reported_success"] for r in hit["gate_readback"]),
                         "caught_by": dict(Counter(r["flagged_by"] for r in hit["gate_readback"]))}
    c_missed = [r for r in by_stack["C"]["trust_200"] if r["wasted_turns"]]
    turns = sum(r["wasted_turns"] for r in c_missed) / len(c_missed)
    miss_rate = overall["response_only"]["false_success"] / overall["response_only"]["injected_faults"]
    receipts = [r["receipt"] for r in gated]
    res = {
        "label": LABEL,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "config": {"runs": opts.runs, "injected_faults": faults, "green_controls": greens, "arms_per_run": len(ARMS), "seed": opts.seed, "fault_rate": opts.fault_rate,
                   "blind_retries": opts.blind_retries, "readback_backoff_s": BACKOFF_S,
                   "python": platform.python_version(), "platform": f"{platform.system()} {platform.machine()}"},
        "overall": overall,
        "by_stack": stacks,
        "fault_shapes": shapes,
        "green_shapes": {f"{s.id}:{g}": {"runs": sum(r["scenario"] == g for r in by_stack[s.id]["gate_readback"]),
                                         "false_positives": sum(r["scenario"] == g and not r["reported_success"] for r in by_stack[s.id]["gate_readback"])}
                         for s in STACKS for g in s.greens},
        "latency": {"evaluation_us": lat([r["eval_us"] for r in gated]),
                    "readback_request_ms": lat([x for r in gated for x in r["readback_ms"]]),
                    "readback_total_ms": lat([r["readback_total_ms"] for r in gated if "readback_total_ms" in r]),
                    "receipt_signing_ms": lat([r["sign_ms"] for r in gated])},
        "receipts": {"issued": len(receipts), "verified": sum(receipt.verify(r) is None for r in receipts)},
        "boundary_probes": probes,
        "cost_model": {"kind": "model, not measurement", "assumptions": cost.ASSUMPTIONS, "turns_per_missed_failure": turns,
                       "response_only_miss_rate": miss_rate, "llm_prices_usd_per_mtok": cost.LLM_PRICES,
                       "sources": [cost.LLM_PRICE_SOURCE, cost.AUDITAL_SOURCE], "rows": cost.model(turns, miss_rate)},
    }

    def dump(name, obj):
        (opts.out / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    dump("results.json", res)
    dump("sample_receipt.json", next(r["receipt"] for r in gated if r["flagged_by"] == "readback"))
    (opts.out / "summary.md").write_text(markdown(res), encoding="utf-8")
    print(terminal(res))
    g = overall["gate_readback"]
    sys.exit(1 if g["false_success"] or g["false_positives"] or res["receipts"]["verified"] != len(receipts) else 0)


if __name__ == "__main__":
    main()
