# Benchmark: trust 200 vs gate + readback

**A controlled fault-injection benchmark on local workflow harnesses. Not live customer telemetry.**

```bash
python3 benchmark/run.py                 # 1,000 runs, writes benchmark/results/
python3 benchmark/run.py --runs 5000 --seed 7
python3 benchmark/receipt.py benchmark/results/sample_receipt.json   # verify a receipt offline
python3 benchmark/test_benchmark.py
```

Python 3 stdlib and SQLite 3.35+. No packages, API keys or external network. Latest numbers: [results/summary.md](results/summary.md).

## Method

Each run picks a stack and a scenario, then replays the same intent through three arms, each with its own fresh state:

| Arm | What it trusts |
|---|---|
| Trust HTTP 200 | The status code |
| Response-only check | The response body. The most any checker without readback can see, LLM or not |
| Gate + readback | Pre-write gate, response body, then an independent read (up to 4 attempts, 14 ms backoff) |

The checks never receive the scenario name. After each run the scorer reads the store directly to decide whether the write landed, and aborts if that disagrees with what was injected.

`--runs` and `--seed` must be positive whole numbers. Faults and greens always sum to `--runs` (1,000 = 500 + 500); the runner checks this for every arm and refuses to write results otherwise.

## Known blind spots

Two limits of gate + readback itself, each probed 25 times outside the main runs:

- **State reverted after the readback: missed 25/25.** A readback only proves state at the moment it was read.
- **Replication lag longer than the polling window: false alarm 25/25.** The write landed but was flagged.

## Scenarios

| Stack | Injected silent 200s | Green controls |
|---|---|---|
| **A** Billing: webhook → refund → customer confirmation | Key-only idempotency replay · refund left `pending` · acknowledged but never posted | Plain refund · legitimate same-key retry · concurrent refund on the same charge · replica lag |
| **B** CRM: MCP `tools/call` → PostgREST-style and Slack-style APIs | 0-row update · `ok: false` · trigger reverts the row after `RETURNING` | Update · no-op update · replica lag · Slack post · busy channel with escaped text |
| **C** Agent loop → SQLite and JSON store | Swallowed `NOT NULL` · foreign key fails at commit after the id is returned · failed file replace | Create · retry of a write that already landed · replica lag · save state |

Several greens are there to provoke false positives. A balance-delta check, for example, fails on the concurrent refund, so Stack A matches by refund id.

The stacks copy the *shape* of n8n, MCP and LangGraph workflows. They do not run those products, and the agent loop follows a scripted policy: after a missed failure it retries the next step `--blind-retries` times (default 3), then re-checks. Wasted turns follow directly from that setting.

### Idempotency is gateway-dependent

The replay fault models a gateway or homegrown cache that looks up the key only. **Stripe does not behave this way**: its idempotency layer [compares parameters and errors on a mismatch](https://docs.stripe.com/api/idempotent_requests). Case [08](../cases/08-idempotency-replay) shows both.

## Receipts

Every gate + readback run is signed with Ed25519 over canonical JSON, including SHA-256 hashes of the intent, response and readback. The key is generated per benchmark and discarded. A valid signature shows the receipt was not altered. To establish who signed it, pin a key you trust with `--pubkey`.

`results/sample_receipt.json` comes from this harness, not from the audital.ai production API, and its signed `issuer` field says so. The format is this benchmark's own, not Audital's production schema. `ed25519.py` is plain Python and not constant-time, so don't use it with real keys.

## Cost model

`cost.py` holds every price and assumption. It is arithmetic, not measurement, and no model was run: change the token counts, failure rate or prices to match your stack.
