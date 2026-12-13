"""python3 benchmark/test_benchmark.py"""
import argparse
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cost
import ed25519
import receipt
import run


class Tests(unittest.TestCase):
    def test_rfc8032_vectors(self):
        for seed, pub, msg, sig in [
            ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60", "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
             "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
            ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb", "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
             "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00")]:
            seed, pub, msg, sig = map(bytes.fromhex, (seed, pub, msg, sig))
            self.assertEqual(ed25519.public_key(seed), pub)
            self.assertEqual(ed25519.sign(seed, msg), sig)
            self.assertTrue(ed25519.verify(pub, msg, sig))
            self.assertFalse(ed25519.verify(pub, msg + b"x", sig))

    def test_receipt_tampering_is_detected(self):
        seed = bytes(32)
        r = receipt.issue(seed, ed25519.public_key(seed), "t", "A", "FLAGGED", "x", {"intent": {"amount": 5}})
        self.assertIsNone(receipt.verify(r))
        for path, value in [(("payload", "verdict"), "VERIFIED"), (("evidence", "intent"), {"amount": 6})]:
            bad = copy.deepcopy(r)
            bad[path[0]][path[1]] = value
            self.assertIsNotNone(receipt.verify(bad))
        self.assertIsNotNone(receipt.verify(r, "00" * 32))

    def test_split_always_sums_to_runs(self):
        self.assertEqual(run.split(1000, 0.5), (500, 500))
        for runs in range(36, 1300):
            for rate in (0.3, 0.5):
                faults, greens = run.split(runs, rate)
                planned = [scenario.startswith("fault_") for _, scenario in run.plan(runs, rate, 1)]
                self.assertEqual((faults + greens, len(planned), sum(planned)), (runs, runs, faults))

    def test_bad_cli_numbers_are_rejected(self):
        for text in ("0", "-1", "1.5", "1e3", "1_000", "+5", " 5", "", "abc", "٣"):
            with self.assertRaises(argparse.ArgumentTypeError, msg=text):
                run.positive_int(text)
        for text in ("0", "1", "nan", "inf", "x"):
            with self.assertRaises(argparse.ArgumentTypeError, msg=text):
                run.fraction(text)

    def test_tiers_count_two_runs_per_write(self):
        self.assertEqual([cost.tier_for(w)[0] for w in cost.VOLUMES], ["Growth", "Scale", "Business"])


if __name__ == "__main__":
    unittest.main()
