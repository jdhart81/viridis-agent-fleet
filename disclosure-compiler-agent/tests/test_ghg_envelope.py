"""GE1-GE3: a ghg-ledger answer passed whole is read as its verified data object.

GE1 {"status": "ok", "data": <ghg result>} compiles to the same draft, with the
    same audit hash, as passing <ghg result> alone.
GE2 Verification is unchanged: a tampered data object inside the envelope is
    still rejected; an error answer is not unwrapped.
GE3 An object that carries its own audit_sha256 is used as sent.
GE4 The MCP structured result {"result": "<json text>"} and the content list
    [{"type": "text", "text": "<json text>"}] are read as the answer they carry.
"""

from __future__ import annotations

import asyncio
import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.core import build  # noqa: E402
from test_core import applicable, facts, real_ghg_result  # noqa: E402


def call(core, ghg_result, framework="esrs-e1"):
    return asyncio.run(core.process({
        "action": "compile_disclosure", "framework": framework,
        "company_facts": facts(), "ghg_result": ghg_result,
        "options": applicable(framework)}))


class GhgEnvelope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ghg = real_ghg_result()

    def test_ge1_whole_answer_equals_data_object(self):
        core = build()
        alone = call(core, deepcopy(self.ghg))
        whole = call(core, {"status": "ok", "data": deepcopy(self.ghg),
                            "first_call_help": {"note": "ignored"}})
        self.assertEqual(alone["status"], "ok")
        self.assertEqual(whole["status"], "ok")
        self.assertEqual(whole["data"]["audit_sha256"], alone["data"]["audit_sha256"])
        self.assertEqual(whole["data"]["filled_datapoints"],
                         alone["data"]["filled_datapoints"])

    def test_ge1_ca_sb253_whole_answer(self):
        whole = call(build(), {"status": "ok", "data": deepcopy(self.ghg)}, "ca-sb253")
        self.assertEqual(whole["status"], "ok")

    def test_ge2_tampered_inside_envelope_is_rejected(self):
        tampered = deepcopy(self.ghg)
        tampered["esrs_e1"]["gross_scope_1"] = "999.000000"
        answer = call(build(), {"status": "ok", "data": tampered})
        self.assertEqual(answer["status"], "error")
        self.assertEqual(answer["error_type"], "GHGVerificationError")

    def test_ge2_error_answer_is_not_unwrapped(self):
        answer = call(build(), {"status": "error", "data": deepcopy(self.ghg)})
        self.assertEqual(answer["status"], "error")
        self.assertEqual(answer["error_type"], "GHGVerificationError")

    def test_ge3_object_with_own_hash_used_as_sent(self):
        own = deepcopy(self.ghg)
        own["status"] = "ok"
        own["data"] = {"audit_sha256": "x"}
        answer = call(build(), own)
        # verified as sent (its extra keys break the hash), never swapped for data
        self.assertEqual(answer["status"], "error")
        self.assertEqual(answer["error_type"], "GHGVerificationError")

    def test_ge4_mcp_structured_result_text(self):
        core = build()
        alone = call(core, deepcopy(self.ghg))
        text = json.dumps({"status": "ok", "data": self.ghg}, indent=2)
        for wrapped in ({"result": text},
                        {"content": [{"type": "text", "text": text}],
                         "isError": False}):
            answer = call(core, wrapped)
            self.assertEqual(answer["status"], "ok", answer.get("message"))
            self.assertEqual(answer["data"]["audit_sha256"],
                             alone["data"]["audit_sha256"])

    def test_ge4_tampered_text_still_rejected(self):
        tampered = deepcopy(self.ghg)
        tampered["esrs_e1"]["gross_scope_1"] = "999.000000"
        answer = call(build(), {"result": json.dumps({"status": "ok", "data": tampered})})
        self.assertEqual(answer["error_type"], "GHGVerificationError")

    def test_ge4_unparseable_or_extra_keys_unchanged(self):
        for wrapped in ({"result": "not json"},
                        {"result": json.dumps({"status": "ok", "data": self.ghg}),
                         "other": 1}):
            answer = call(build(), wrapped)
            self.assertEqual(answer["error_type"], "GHGVerificationError")


if __name__ == "__main__":
    unittest.main()
