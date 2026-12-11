# The 200 OK Lie Index

**APIs and agent patterns that return `HTTP 200 OK` when the action failed.**

HTTP 200 OK only proves a handler returned, not that state changed. AI agents treat 200 as "done" and move on.

This repo collects the 200 OK failures agents hit most often. Each one comes with a local repro you can run in a second (no API keys, no network) and a 3-line deterministic readback check that catches it in microseconds with 0 LLM tokens.

```bash
git clone https://github.com/abibismail/silent-200-index && cd silent-200-index
./run-all.sh                          # all 10 cases
bash cases/06-zero-row-update/repro.sh  # just one
```

Needs only `bash`, `curl` and `python3` (stdlib).

## The index

| # | Pattern | Where you'll see it | What the 200 hides | Check that catches it |
|---|---|---|---|---|
| [01](cases/01-graphql-errors-array) | GraphQL `errors[]` / `userErrors[]` | Shopify Admin, GitHub GraphQL v4, Linear, most GraphQL servers | Mutation rejected (missing scope, validation); `data.productUpdate` is `null` | `errors` empty, `userErrors` empty, readback field == intended |
| [02](cases/02-slack-ok-false) | `{"ok": false}` | Slack Web API | `not_in_channel`, `channel_not_found`, `invalid_auth`… nothing posted | `ok is True`, `ts` returned, `ts` present in channel history |
| [03](cases/03-async-webhook-run-uuid) | 200 + `runUuid`, work runs later | Workflow webhooks set to "respond immediately" (n8n, Make, Zapier-style), job queues | The run fails after the response is sent | Poll run to a terminal state == `succeeded`, then read the target record |
| [04](cases/04-payment-soft-failure) | Payment soft failure | Stripe PaymentIntents (`requires_action`, `processing`), most PSPs with 3-D Secure | Money not collected; invoice still open | `status == "succeeded"`, no `last_payment_error`, invoice `paid` |
| [05](cases/05-partial-success-batch) | Partial-success batch | Mailchimp batch subscribe, CRM/email bulk endpoints | 2 of 3 records rejected, reported in `errors[]` | `error_count == 0`, every intended record present on readback |
| [06](cases/06-zero-row-update) | Silent 0-row UPDATE | PostgREST / Supabase under RLS, any `UPDATE … WHERE` with an expired token or wrong ID | Filter matched nothing; `200 []` (or `204`) | Affected rows == 1, returned row and readback row show the new value |
| [07](cases/07-empty-body-encoding) | Empty body, mangled or truncated payload | Save endpoints returning `200` + empty body; Latin-1 defaults; MySQL non-strict `VARCHAR` truncation | Stored text is mojibake and cut to 24 chars | Readback value == sent value, byte for byte |
| [08](cases/08-idempotency-replay) | Idempotency replay | Any API that caches responses by `Idempotency-Key` (Stripe replays with `Idempotent-Replayed: true`) | Reused key returns the *old* response; the new delta is never applied | Returned id is new, amount matches, balance moved by exactly the delta |
| [09](cases/09-swallowed-db-error) | Swallowed DB error | API gateways, BFFs, resolvers with catch-all "never 500" handlers | `NOT NULL` violation turned into `{"success": true, "data": null}` | `data` non-null, exactly one record with the ref, fields match |
| [10](cases/10-exit-0-empty-artifact) | Exit 0, empty artifact | Shell pipelines without `pipefail`, agent tool runners, CI steps | Exporter crashed; `gzip` exited 0 and wrote a 20-byte empty archive | Exit 0 **and** artifact has ≥ N data rows (a size check passes, wrongly) |

The mocks copy the *response shapes* these services document publicly, so the failure is easy to recognise. They are not affiliated with or endorsed by any vendor.

## What a repro shows

Every `cases/NN-*/repro.sh` prints four things:

1. **Before**: the downstream state.
2. **Agent writes**: the raw `HTTP/1.1 200 OK` response, headers and body.
3. **Readback**: the same downstream state, unchanged (or wrong).
4. **Check**: `check.py` runs against the captured JSON and prints `✗ LIE CAUGHT`.

```text
── Agent writes
HTTP/1.1 200 OK
Content-Type: application/json; charset=utf-8
Content-Length: 2
Content-Range: */0

[]
HTTP/1.1 200 OK → agent: "task 7 closed" ✓ moves on

── Readback (service role)
GET /rest/v1/tasks?id=eq.7 →
[{"id": 7, "owner": "user_123", "status": "open"}]

── Deterministic post-write readback check (check.py)
  assert isinstance(write, list) and len(write) == 1, f"{len(write)} rows updated (expected 1)"
  assert write[0]["status"] == intent["status"], f"returned status {write[0]['status']!r}"
  assert after and after[0]["status"] == intent["status"], f"readback status is {after[0]['status']!r}"

✗ LIE CAUGHT  0 rows updated (expected 1)
  3-line readback check · 5.7 µs · 0 LLM tokens
```

A repro exits `0` only when the write really returned `HTTP/1.1 200 OK` **and** the check caught the failure, so `./run-all.sh` doubles as the test suite.

## The rule

Never trust the status line. After every write, check three things:

1. **Envelope**: the body's own success signal (`errors`, `ok`, `status`, `error_count`, `exit_code`).
2. **Effect**: the write response describes the change you asked for (new id, right amount, 1 row).
3. **Readback**: an independent read of the resource shows the intended state.

Each `check.py` is exactly that: `check(intent, write, before, after)` with three lines. The timing printed covers the check itself (a few µs); the readback is one extra GET.

## Layout

```
cases/NN-name/
  repro.sh   # starts the mock, does before → write → readback → check
  server.py  # the lying endpoint (stdlib HTTP server, in-memory or SQLite state)
  check.py   # the 3-line readback check
lib/         # shared mock server, shell helpers, check runner
run-all.sh   # runs every case; non-zero exit if any fails to reproduce
```

## Contributing: add an API that lied to your agent

Got a 200 OK that wasn't? Open a PR with `cases/11-your-case/`:

- `server.py`: smallest mock that returns the real response shape (redact anything private).
- `repro.sh`: copy an existing one; it must print `HTTP/1.1 200 OK` and the unchanged state.
- `check.py`: a 3-line `check(intent, write, before, after)` that catches it.
- A row in the table above saying where you saw it.

`./run-all.sh` must pass. Issues with a raw response and no code are welcome too.

## License

[MIT](LICENSE)

---

<sub>If you'd rather not hand-write these checks: [`npx -y @audital/mcp-server`](https://www.npmjs.com/package/@audital/mcp-server) runs post-write verification as an MCP server, there's a [browser sandbox](https://audital.ai/?utm_source=github&utm_medium=repo&utm_campaign=silent_200_index#demo), and a free read-only [Grok Bot template](https://x.ai/bot/rbRMOG5Dc_9Ycd2_isJiC).</sub>
