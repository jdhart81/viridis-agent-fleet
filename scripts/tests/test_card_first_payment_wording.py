"""I4: every paid-tool description and describe_agent pricing block lists card
payment first; USDC (x402) and escrow wording comes after it. No price changes.

CF1 Any tool docstring in an agent adapter that states a per-call price and
    names a payment rail says "Pay by card" before any USDC / x402 / escrow
    wording.
CF2 The registry manifests (deploy/**/tools.json) follow the same order.
CF3 describe() pricing for the priced agents carries pay_with in the exact
    order card_checkout, seat, x402, escrow.
CF4 Prices are unchanged: each docstring price equals the describe() price.
CF5 llms.txt mentions card payment before x402.
CF6 Rail-naming descriptions point at the gateway's pay_by_card field.
CF7 docs/HOSTED_MCP.md lists card before x402 and names redeem_credit_code.
"""
from __future__ import annotations

import ast
import importlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRICE_RX = re.compile(r"Price:\s*\$\d|per call after \d+ free calls")
LATER_RAILS = ("USDC", "x402", "escrow_checkout")


def _priced_docstrings():
    for adapter in sorted(ROOT.glob("*-agent/adapters/mcp_server.py")):
        tree = ast.parse(adapter.read_text())
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                doc = ast.get_docstring(node) or ""
                if PRICE_RX.search(doc):
                    yield f"{adapter.parent.parent.name}:{node.name}", doc


def _card_first(text: str) -> bool:
    """True when no payment rail is named, or card is named before every rail.

    A price with no rail named (agent-hive-orchestrator solve) has nothing to
    reorder; which rails it accepts is a gateway decision, not wording."""
    if not any(r in text for r in LATER_RAILS + ("/seats",)):
        return True
    card = text.find("Pay by card")
    if card < 0:
        return False
    later = [text.find(r) for r in LATER_RAILS if r in text]
    return all(card < i for i in later)


def test_cf1_tool_docstrings_card_first():
    found = list(_priced_docstrings())
    assert len(found) >= 3, "expected the priced tools to be detected"
    bad = [name for name, doc in found if not _card_first(doc)]
    assert not bad, f"card payment must be listed first in: {bad}"


def test_cf2_registry_manifests_card_first():
    bad, checked = [], 0
    for manifest in sorted(ROOT.glob("deploy/**/tools.json")):
        data = json.loads(manifest.read_text())
        tools = data.get("tools", data) if isinstance(data, dict) else data
        for tool in tools if isinstance(tools, list) else []:
            desc = tool.get("description", "") if isinstance(tool, dict) else ""
            if PRICE_RX.search(desc):
                checked += 1
                if not _card_first(desc):
                    bad.append(f"{manifest.relative_to(ROOT)}:{tool.get('name')}")
    assert checked >= 6, "expected the priced manifest entries to be detected"
    assert not bad, f"card payment must be listed first in: {bad}"


PRICED = {
    "ghg-ledger-agent": "1.00",
    "taxcredit-engine-agent": "2.00",
    "quantity-takeoff-agent": "0.50",
    "disclosure-compiler-agent": None,  # priced in minor units, checked below
}
EXPECTED_ORDER = ["card:", "card: monthly seat", "x402:", "escrow:"]


def _describe(agent_dir: str) -> dict:
    sys.path.insert(0, str(ROOT / agent_dir))
    try:
        for mod in [m for m in sys.modules if m == "src" or m.startswith("src.")]:
            del sys.modules[mod]
        core = importlib.import_module("src.core")
        return core.build().describe()
    finally:
        sys.path.remove(str(ROOT / agent_dir))


def test_cf3_describe_pay_with_order():
    for agent_dir in PRICED:
        pay_with = _describe(agent_dir)["pricing"]["pay_with"]
        assert len(pay_with) == 4, agent_dir
        for entry, prefix in zip(pay_with, EXPECTED_ORDER):
            assert entry.startswith(prefix), (agent_dir, pay_with)
        assert "credit pack" in pay_with[0] and "/seats" in pay_with[1]
        assert "pay_by_card" in pay_with[0]


def test_cf4_prices_unchanged():
    expected = {"ghg-ledger-agent": "$1.00", "taxcredit-engine-agent": "$2.00",
                "regulatory-radar-agent": "$0.25"}
    docs = dict(_priced_docstrings())
    for agent_dir, price in expected.items():
        hits = [d for k, d in docs.items() if k.startswith(agent_dir + ":")]
        assert hits and all(price in d for d in hits), agent_dir
    for agent_dir, price in PRICED.items():
        pricing = _describe(agent_dir)["pricing"]
        assert pricing["free_calls_per_day"] == 10
        if price is not None:
            assert pricing["price_usd_per_call"] == price
        else:
            assert pricing["price_minor_per_compile"] == 200


def test_cf6_wording_names_the_gateway_field():
    """The gateway's 402 carries the card link in `pay_by_card` (PG28);
    every rail-naming tool description points at that field."""
    for name, doc in _priced_docstrings():
        if any(r in doc for r in LATER_RAILS):
            assert "pay_by_card" in doc, name


def test_cf7_hosted_docs_card_first():
    text = (ROOT / "docs" / "HOSTED_MCP.md").read_text()
    card = text.find("**Card (listed first):**")
    assert 0 < card < text.find("**x402 (USDC on Base)")
    assert "redeem_credit_code" in text


def test_cf5_llms_txt_card_first():
    text = (ROOT / "llms.txt").read_text()
    assert "pay by card" in text.lower()
    assert text.lower().find("pay by card") < text.find("x402 USDC")
