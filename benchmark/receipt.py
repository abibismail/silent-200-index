#!/usr/bin/env python3
"""Sign and verify receipts offline.

  python3 benchmark/receipt.py benchmark/results/sample_receipt.json [--pubkey HEX]

The signature proves the receipt was not altered after signing by the holder of that key. It does
not prove who holds the key: pin a public key you obtained elsewhere with --pubkey for that.
This is the benchmark's own illustrative format, not Audital's production receipt schema.
"""
import hashlib
import json
import sys
import time

import ed25519

VERIFY_COMMAND = "python3 benchmark/receipt.py benchmark/results/sample_receipt.json"


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def issue(seed, pub, run_id, stack, verdict, reason, evidence):
    payload = {
        "schema": "silent-200-benchmark-receipt/v1",
        "issuer": "silent-200-index local benchmark harness. NOT an audital.ai production API receipt.",
        "environment": "controlled-fault-injection (not customer telemetry)",
        "run_id": run_id, "stack": stack, "verdict": verdict, "reason": reason, "llm_tokens": 0,
        "evidence_sha256": {k: digest(v) for k, v in evidence.items()},
        "issued_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    return {"payload": payload, "evidence": evidence, "alg": "Ed25519", "public_key": pub.hex(),
            "signature": ed25519.sign(seed, canonical(payload), pub).hex()}


def verify(receipt, pubkey=None):
    """Return None if valid, else the reason it is not."""
    if pubkey and receipt["public_key"] != pubkey:
        return "public key does not match the pinned key"
    if not ed25519.verify(bytes.fromhex(receipt["public_key"]), canonical(receipt["payload"]), bytes.fromhex(receipt["signature"])):
        return "bad signature"
    if {k: digest(v) for k, v in receipt["evidence"].items()} != receipt["payload"]["evidence_sha256"]:
        return "evidence does not match the signed hashes"
    return None


if __name__ == "__main__":
    if len(sys.argv) not in (2, 4) or (len(sys.argv) == 4 and sys.argv[2] != "--pubkey"):
        sys.exit(__doc__)
    try:
        with open(sys.argv[1], encoding="utf-8") as f:
            rec = json.load(f)
        err = verify(rec, sys.argv[3] if len(sys.argv) == 4 else None)
    except OSError as e:
        sys.exit(f"cannot read receipt: {e}")
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        sys.exit(f"INVALID: malformed receipt ({type(e).__name__}: {e})")
    print(f"INVALID: {err}" if err else f"VALID Ed25519 signature · benchmark harness receipt, not a production audital.ai receipt · {rec['payload']['verdict']} · {rec['payload']['reason']}")
    sys.exit(1 if err else 0)
