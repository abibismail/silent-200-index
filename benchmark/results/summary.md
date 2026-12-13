# Silent-200 benchmark: 1,000 controlled fault-injection runs, 3 local workflow harnesses

> **Controlled fault-injection benchmark on local workflow harnesses. NOT live customer telemetry.**

500 injected faults + 500 green controls = 1,000 runs, each replayed through all three arms.

## Known blind spots of gate + readback (controlled fault injection, local harness)

| Boundary probe | Result | What it means |
| --- | --- | --- |
| State reverted after the readback | **Missed 25/25** | A readback proves state at the moment it was read. Later reversions need a later check. |
| Replication lag longer than the polling window | **False alarm 25/25** | The write landed but was flagged. Read from the primary, or poll longer than your worst lag. |

Both are architectural limits. They ran as separate probes and are **not** in the 1,000 runs or the percentages below.

## Reliability (controlled fault injection, local harness)

| Metric | Trust HTTP 200 | Response-only check | Gate + readback |
| --- | --- | --- | --- |
| Injected silent 200s reported as success | 500/500 (100.0%) | 220/500 (44.0%) | 0/500 (0.0%) |
| Injected silent 200s caught | 0/500 (0.0%) | 280/500 (56.0%) | 500/500 (100.0%) |
| False positives on green controls | 0/500 (0.0%) | 0/500 (0.0%) | 0/500 (0.0%) |
| Wrong downstream actions taken | 500 | 220 | 0 |
| Wasted loop turns (Stack C, scripted) | 830 | 550 | 0 |
| Added readback requests | 0 | 0 | 1556 |
| LLM tokens used by the check | 0 | 0 | 0 |

## Silent failures reported as success, by stack (controlled fault injection, local harness)

| Stack | Faults / greens | Trust HTTP 200 | Response-only check | Gate + readback | Gate + readback false positives |
| --- | --- | --- | --- | --- | --- |
| A · Billing & refunds | 167 / 167 | 167 | 55 | 0 | 0 |
| B · CRM & data writes | 167 / 166 | 167 | 55 | 0 | 0 |
| C · Multi-step agent loops | 166 / 167 | 166 | 110 | 0 | 0 |

## Latency of the gate + readback arm (controlled fault injection, local harness, this machine)

| Measure | p50 | p95 |
| --- | --- | --- |
| Check evaluation | 7.0 µs | 15.9 µs |
| One local readback request | 0.20 ms | 0.27 ms |
| Readback incl. polling | 0.23 ms | 18.45 ms |
| Ed25519 receipt signing (pure Python) | 2.33 ms | 2.41 ms |

Loopback only. A real readback costs one network round trip to your system, and a hosted verifier adds its own.

## Monthly cost (arithmetic model, not measurement or customer spend)

| Writes/mo | Claude Sonnet 5.5<br>($2.00 in / $10.00 out per 1M) | Claude Opus 5.5<br>($4.00 in / $20.00 out per 1M) | Audital flat tier |
| --- | --- | --- | --- |
| 50,000 | $207.10 | $414.20 | $99 Growth |
| 150,000 | $621.30 | $1,242.60 | $299 Scale |
| 500,000 | $2,071.00 | $4,142.00 | $1,250 Business |

- LLM columns price a check that sees only the response. **No model was run**: each is assigned the stand-in's 220/500 (44.0%) miss rate.
- LLM rates are Anthropic first-party list prices without caching or batch discounts. Source: https://platform.claude.com/docs/en/about-claude/pricing (read 2026-12-13).
- Assumed: 1,200 input + 150 output tokens per check, 1% silent-failure rate (illustrative), 5 wasted turns per missed failure (from Stack C's scripted policy) at 4,000 + 300 tokens. Token counts are held equal across models, although tokenizers differ.
- Audital counts 2 runs per verified write (gate + readback), so 150k writes needs Scale, not Growth. Source: https://audital.ai/pricing (read 2026-12-13).
- **Scope: current frontier models only.** Smaller models are not priced here. They cost less, and a small-model check can cost less than the Audital flat tier.
- **The case for readback is coverage, not price.** A check that sees only the response cannot detect 4 of these 9 fault shapes, whatever the model: 220/500 (44.0%) of the injected faults in this mix. In Stack C, each missed fault also triggers the scripted retry loop counted above.
- A larger model does not remove that gap. Claude Sonnet 5.5 and Claude Opus 5.5 model at $207 to $4,142/mo across these volumes. Any of these models could catch the same faults if it were also given a readback.
- Gate + readback caught 500/500 (100.0%) of the tested shapes with 0 LLM tokens and a check that evaluates in microseconds. The readback itself is an extra request, at network speed.
- The same checks self-hosted, as in this repo, have no licence fee. Your own API, hosting and engineering costs are excluded everywhere.

## Operating shift (qualitative, not measured)

|  | Trust 200 / manual | Gate + readback |
| --- | --- | --- |
| How a silent failure surfaces | Later, from a customer or a broken next step | At the write, before the next step runs |
| What the next step acts on | A status code | State read back from the system of record |
| Evidence | Logs saying 200 | Signed receipt whose integrity anyone can check offline |
| What you take on | Manual re-checks | One check per write type, plus added reads |

## Sample receipt (benchmark harness, not production)

[`sample_receipt.json`](sample_receipt.json) was signed by this local harness with a throwaway key. It is **not** a receipt from the audital.ai production API. Verify it from the repo root:

```bash
python3 benchmark/receipt.py benchmark/results/sample_receipt.json
```

A valid signature shows the receipt was not altered after signing. It does not prove who signed it.

## What this does not show

- Trusting 200 misses 100% **by construction**: every injected fault returns 200. The 50% fault rate is a test setting, not how often this happens in production.
- The 500 faults are repetitions of 9 shapes the checks were written for, so 100% is coverage of those shapes, not a prediction for unknown ones.
- The response-only arm is a deterministic stand-in. No LLM was run. A model that is also given a readback could catch these too. Its catch rate depends on the fault mix: 5 of 9 shapes are visible in the response.
- This runs the open pattern locally. It does not call or measure Audital's hosted service.

Reproduce: `python3 benchmark/run.py --runs 1000 --seed 200` · Python 3.15.0 · Darwin arm64
