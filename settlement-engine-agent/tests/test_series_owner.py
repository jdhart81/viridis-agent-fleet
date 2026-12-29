"""S11: who may write to a series' ledger."""
import asyncio
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.core import build, slot_in_future  # noqa: E402


def run(agent, **payload):
    return asyncio.run(agent.process(payload))


def obs(slot, value):
    return {"slot": slot, "value": value, "source_url": "https://example.org/doc", "source_sha256": "a" * 64,
            "observed_at": "2026-11-03T12:00:00Z"}


class SeriesOwner(unittest.TestCase):
    def setUp(self):
        self.a = build()
        self.reg = dict(action="register_series", name="s", unit="u", aggregate="mean", n_expected=4, source="src",
                        period_start="2026-11-03T00:00:00Z", period_end="2026-11-04T00:00:00Z", meta={"tz": "America/Chicago"})
        r = run(self.a, **self.reg)
        self.sid, self.token = r["series_id"], r["owner_token"]

    def ingest(self, *o, **kw):
        return run(self.a, action="ingest", series_id=self.sid, observations=list(o), **kw)

    def value(self, slot):
        return self.a.store.series[self.sid].obs[slot]["value"]

    def test_stranger_adds_but_never_replaces(self):
        self.assertEqual(self.ingest(obs("t1", 30))["added"], 1)
        r = self.ingest(obs("t1", 99), obs("t2", 31))
        self.assertEqual((r["replaced"], r["added"], len(r["rejected"])), (0, 1, 1))
        self.assertIn("owner_token", r["rejected"][0]["why"])
        self.assertEqual(self.value("t1"), "30")

    def test_owner_corrects_and_first_use_locks_the_series(self):
        self.ingest(obs("t1", 30))
        self.assertEqual(self.ingest(obs("t1", 31), owner_token=self.token)["replaced"], 1)
        self.assertEqual(self.ingest(obs("t2", 1))["error"]["code"], "owner_token_required")
        self.assertEqual(self.ingest(obs("t2", 32), owner_token=self.token)["added"], 1)

    def test_wrong_token_is_an_error_not_open_access(self):
        for bad in ("own_wrong", 5, ["x"], True):
            self.assertEqual(self.ingest(obs("t9", 1), owner_token=bad)["error"]["code"], "bad_owner_token")
        self.assertEqual(len(self.a.store.series[self.sid].obs), 0)

    def test_reregistering_never_hands_out_a_token(self):
        r = run(self.a, **self.reg)
        self.assertTrue(r["existing"]); self.assertNotIn("owner_token", r)

    def test_token_is_not_stored_or_listed(self):
        self.assertNotIn(self.token, repr(vars(self.a)))
        self.assertNotIn(self.token, json.dumps(run(self.a, action="list_series")))

    def test_series_from_before_tokens_take_new_slots_only(self):     # the live ERCOT feed
        del self.a._series_owners
        self.assertEqual(self.ingest(obs("2026-11-03T00:15", 30))["added"], 1)
        self.assertEqual(self.ingest(obs("2026-11-03T00:15", 99))["replaced"], 0)
        self.assertEqual(self.ingest(obs("2026-11-03T00:30", 1), owner_token=self.token)["error"]["code"], "bad_owner_token")

    def test_future_slot_needs_the_owner(self):
        later = (datetime.now(timezone.utc) + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M")
        r = self.ingest(obs(later, 5))
        self.assertEqual((r["added"], len(r["rejected"])), (0, 1))
        self.assertEqual(self.ingest(obs(later, 5), owner_token=self.token)["added"], 1)

    def test_slot_clock(self):
        now = datetime.now(timezone.utc)
        for tz, off in (("America/Chicago", -5), ("Nowhere/Bad", 14), (None, 14)):
            local = now + timedelta(hours=off)
            self.assertFalse(slot_in_future((local - timedelta(hours=1.1)).strftime("%Y-%m-%dT%H:%M"), tz), tz)
            self.assertTrue(slot_in_future((local + timedelta(hours=1.1)).strftime("%Y-%m-%dT%H:%M"), tz), tz)
        self.assertFalse(slot_in_future("t1", None)); self.assertFalse(slot_in_future("tree-7", "UTC"))


if __name__ == "__main__":
    unittest.main()
