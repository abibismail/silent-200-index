"""Monthly cost MODEL. Arithmetic on published prices and the stated assumptions, not a measurement."""

VOLUMES = [50_000, 150_000, 500_000]

# First-party API list prices, USD per 1M tokens (no caching, no batch discount).
LLM_PRICE_SOURCE = "https://platform.claude.com/docs/en/about-claude/pricing (read 2026-12-13)"
# Frontier models only. Smaller models cost less; the summary says so.
LLM_PRICES = {"Claude Sonnet 5.5": (2.00, 10.00), "Claude Opus 5.5": (4.00, 20.00)}

# Audital counts RUNS: gate + readback on one write = 2 runs.
AUDITAL_SOURCE = "https://audital.ai/pricing (read 2026-12-13)"
RUNS_PER_WRITE = 2
AUDITAL_TIERS = [("Growth", 99, 150_000), ("Scale", 299, 600_000), ("Business", 1250, 2_500_000)]

ASSUMPTIONS = {
    "check_input_tokens": 1200,   # instructions + intent + response
    "check_output_tokens": 150,   # verdict; billed thinking tokens would add to this
    "turn_input_tokens": 4000,    # agent context re-sent on each wasted turn
    "turn_output_tokens": 300,
    "silent_failure_rate": 0.01,  # illustrative, NOT measured; replace with your own
}


def usd(price, tokens_in, tokens_out):
    return (price[0] * tokens_in + price[1] * tokens_out) / 1e6


def tier_for(writes):
    return next(t for t in AUDITAL_TIERS if writes * RUNS_PER_WRITE <= t[2])


def model(turns_per_missed_failure, response_only_miss_rate, a=ASSUMPTIONS):
    rows = []
    for w in VOLUMES:
        name, price, runs = tier_for(w)
        failures = w * a["silent_failure_rate"]
        missed = failures * response_only_miss_rate
        llm = {}
        for m, p in LLM_PRICES.items():
            check = w * usd(p, a["check_input_tokens"], a["check_output_tokens"])
            waste = missed * turns_per_missed_failure * usd(p, a["turn_input_tokens"], a["turn_output_tokens"])
            llm[m] = {"check_usd": round(check, 2), "wasted_turns_usd": round(waste, 2), "total_usd": round(check + waste, 2)}
        rows.append({"writes_per_month": w, "llm_response_only": llm,
                     "modelled_silent_failures": round(failures), "modelled_missed_without_readback": round(missed),
                     "audital": {"tier": name, "usd": price, "runs_used": w * RUNS_PER_WRITE, "runs_included": runs}})
    return rows
