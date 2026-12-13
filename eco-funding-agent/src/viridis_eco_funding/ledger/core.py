"""Standing Ledger core rules: the proved model, in integers.

Every function here mirrors, line for line, a definition in ``proofs/StandingLedger.lean``
(Lean 4, core library only), where the rules are machine-checked. Keep the two in step:
``tests/test_invariant_8_standing_ledger.py`` checks this module against the output
vectors that the Lean file evaluates.

Units are non-negative integers (micro complexity-hectares), so every identity is exact.

A node carries four numbers:

* ``h``    high-water mark: the highest effective reading ever seen;
* ``w``    recognised level: the highest level held for ``V`` consecutive periods;
* ``win``  the most recent effective readings, newest first (at most ``V + 1``);
* ``x``    the latest effective reading.
"""

from __future__ import annotations

from typing import Any

RESERVE_DENOMINATOR = 10_000


def list_min(values: list[int]) -> int:
    """Minimum of a window (0 for an empty one, which never occurs)."""
    return min(values) if values else 0


def init_node(baseline: int) -> dict[str, Any]:
    """Everything standing at baseline is recognised."""
    return {"h": baseline, "w": baseline, "win": [baseline], "x": baseline}


def eff_reading(node: dict[str, Any], cap: int | None, reading: int | None) -> int:
    """Effective reading.

    * No reading this period: nothing above the recognised level counts as observed.
    * A reading above the gain ceiling is clipped to ``h + cap``.
    """
    if reading is None:
        return min(node["x"], node["w"])
    if cap is None:
        return reading
    return min(reading, node["h"] + cap)


def step(vesting: int, cap: int | None, node: dict[str, Any], reading: int | None) -> dict[str, Any]:
    """One period for one node."""
    x = eff_reading(node, cap, reading)
    win = ([x] + node["win"])[: vesting + 1]
    w = max(node["w"], list_min(win)) if len(win) == vesting + 1 else node["w"]
    return {"h": max(node["h"], x), "w": w, "win": win, "x": x}


def run(vesting: int, cap: int | None, baseline: int, readings: list[int | None]) -> dict[str, Any]:
    node = init_node(baseline)
    for reading in readings:
        node = step(vesting, cap, node, reading)
    return node


def gain(acct: dict[str, Any]) -> int:
    """Recognised gain above baseline."""
    return max(0, acct["node"]["w"] - acct["base"])


def reserve(reserve_bps: int, acct: dict[str, Any]) -> int:
    """Share of gain held back for connectivity."""
    return gain(acct) * reserve_bps // RESERVE_DENOMINATOR


def assignable(reserve_bps: int, acct: dict[str, Any]) -> int:
    """Gain still free to assign as cover."""
    return max(0, gain(acct) - reserve(reserve_bps, acct) - acct["out"])


def shortfall(acct: dict[str, Any]) -> int:
    """Standing complexity below the recognised level."""
    return max(0, acct["node"]["w"] - acct["node"]["x"])


def open_obligation(acct: dict[str, Any]) -> int:
    """Shortfall not yet covered."""
    return max(0, shortfall(acct) - acct["cover"])


def cover_refusal(horizon: int, reserve_bps: int, src: dict[str, Any], dst: dict[str, Any],
                  amount: int) -> str:
    """Why a cover is refused, or "" if it is allowed (Lean: ``coverOK``)."""
    if dst.get("kind", 0) == 0 and src.get("kind", 0) != 0:
        return ("economic gain never answers for an ecological shortfall: the economy "
                "balances against the ecological ledger")
    if src["basin"] != dst["basin"]:
        return "source and target are in different basins"
    if dst["cls"] > src["cls"]:
        return "source condition class is lower than the target's (like for like)"
    if dst["repl"] > horizon:
        return ("target is irreversible: its replacement time exceeds the basin's restoration "
                "horizon, so only its own regrowth can meet the obligation")
    if amount <= 0:
        return "amount must be positive"
    if amount > assignable(reserve_bps, src):
        return "amount exceeds the source's assignable gain"
    if amount > open_obligation(dst):
        return "amount exceeds the target's open obligation"
    return ""


def apply_cover(horizon: int, reserve_bps: int, src: dict[str, Any], dst: dict[str, Any],
                amount: int) -> tuple[dict[str, Any], dict[str, Any], str]:
    """Apply a cover if allowed. Accounts are not mutated; new ones come back."""
    reason = cover_refusal(horizon, reserve_bps, src, dst, amount)
    if reason:
        return src, dst, reason
    return {**src, "out": src["out"] + amount}, {**dst, "cover": dst["cover"] + amount}, ""
