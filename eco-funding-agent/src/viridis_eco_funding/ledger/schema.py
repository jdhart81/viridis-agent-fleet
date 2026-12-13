"""Standing Ledger schema (``vef-ledger/0.1``). Accounting simulation only.

A ledger keeps standing complexity on the books for a set of *nodes* grouped in *basins*.
A node is any self-maintaining unit, ecological (a woodland, a wetland) or economic (a
farm, a mill, a household): one graph and one ledger, with the same rules for both kinds.

* Each basin sets ``vesting_periods`` (how long a level must persist before it is
  recognised) and ``restoration_horizon_periods`` (a node whose replacement time is
  longer than this is irreversible).
* Each node sets its basin, kind, condition class (1 to 5, higher is better; 5 is
  reference condition), baseline complexity, replacement time and, optionally, a ceiling
  on recognised gain per period.

Quantities are complexity-hectares (K = D* x ECA), settled in integer micro units. They
are ecological measures. Nothing here is a price, a claim on anything, or an instruction
to move money.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from .._decimal import ZERO, floor_int, pinned
from ..canonical import to_canonical_data
from ..constants import LEDGER_SCHEMA
from ..pool.schema import PoolSpecError, _dec, _int, _obj, _only, _text

UNITS_PER_COMPLEXITY_HA = 1_000_000
MAX_NODES = 500
MAX_BASINS = 100
MAX_HORIZON = 600
MAX_COMPLEXITY_HA = Decimal(10) ** 12
KINDS = ("ecological", "economic")
BASES = ("declared", "intelligence_bound")
DEFAULT_RESERVE_BPS = 1000
"""v0.1 convention: one tenth of recognised gain is held back for connectivity."""

LEDGER_NOTICE = ("ACCOUNTING SIMULATION ONLY. Quantities are complexity-hectares, an ecological "
                 "measure, not prices. This software holds and moves nothing, and no result here "
                 "is a claim on anything. Any real arrangement built on these rules needs legal "
                 "review before money moves.")


class LedgerSpecError(ValueError):
    pass


def _wrap(func, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except PoolSpecError as exc:
        raise LedgerSpecError(str(exc)) from exc


@pinned
def to_units(value: Decimal, field: str) -> int:
    """Complexity-hectares -> integer micro units (floor, so monotone and conservative)."""
    if value < ZERO:
        raise LedgerSpecError(f"{field}: must not be negative")
    if value > MAX_COMPLEXITY_HA:
        raise LedgerSpecError(f"{field}: larger than {MAX_COMPLEXITY_HA} complexity-ha")
    return floor_int(value * UNITS_PER_COMPLEXITY_HA)


@pinned
def normalize_ledger(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise LedgerSpecError("ledger: expected an object")
    data = to_canonical_data(raw)
    _wrap(_only, data, {"schema", "ledger_id", "name", "horizon_periods", "period_label",
                        "reserve_bps", "calendar", "basins", "nodes"}, "ledger")
    if data.get("schema", LEDGER_SCHEMA) != LEDGER_SCHEMA:
        raise LedgerSpecError(f"schema: expected {LEDGER_SCHEMA!r}")
    horizon = _wrap(_int, data.get("horizon_periods"), "horizon_periods", 1, MAX_HORIZON)

    basins_raw = data.get("basins")
    if not isinstance(basins_raw, list) or not basins_raw:
        raise LedgerSpecError("basins: expected a non-empty list")
    if len(basins_raw) > MAX_BASINS:
        raise LedgerSpecError(f"basins: at most {MAX_BASINS}")
    basins: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(basins_raw):
        field = f"basins[{index}]"
        spec = _wrap(_obj, item, field)
        _wrap(_only, spec, {"id", "name", "vesting_periods", "restoration_horizon_periods"}, field)
        basin_id = _wrap(_text, spec.get("id"), f"{field}.id", max_len=120)
        if basin_id in basins:
            raise LedgerSpecError(f"{field}.id: duplicate basin id {basin_id!r}")
        basins[basin_id] = {
            "id": basin_id,
            "name": _wrap(_text, spec.get("name"), f"{field}.name", required=False),
            "vesting_periods": _wrap(_int, spec.get("vesting_periods"),
                                     f"{field}.vesting_periods", 1, MAX_HORIZON),
            "restoration_horizon_periods": _wrap(
                _int, spec.get("restoration_horizon_periods"),
                f"{field}.restoration_horizon_periods", 1, 100_000),
        }

    nodes_raw = data.get("nodes")
    if not isinstance(nodes_raw, list) or not nodes_raw:
        raise LedgerSpecError("nodes: expected a non-empty list")
    if len(nodes_raw) > MAX_NODES:
        raise LedgerSpecError(f"nodes: at most {MAX_NODES}")
    nodes: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(nodes_raw):
        field = f"nodes[{index}]"
        spec = _wrap(_obj, item, field)
        _wrap(_only, spec, {"id", "name", "basin", "kind", "condition_class", "site_id",
                            "baseline_k", "replacement_periods", "replacement_basis",
                            "max_gain_per_period_k", "gain_ceiling_basis"}, field)
        node_id = _wrap(_text, spec.get("id"), f"{field}.id", max_len=120)
        if node_id in nodes:
            raise LedgerSpecError(f"{field}.id: duplicate node id {node_id!r}")
        basin = _wrap(_text, spec.get("basin"), f"{field}.basin", max_len=120)
        if basin not in basins:
            raise LedgerSpecError(f"{field}.basin: unknown basin {basin!r}")
        kind = spec.get("kind", "ecological")
        if kind not in KINDS:
            raise LedgerSpecError(f"{field}.kind: expected one of {list(KINDS)}")
        replacement_basis = spec.get("replacement_basis", "declared")
        if replacement_basis not in BASES:
            raise LedgerSpecError(f"{field}.replacement_basis: expected one of {list(BASES)}")
        ceiling = spec.get("max_gain_per_period_k")
        ceiling_basis = spec.get("gain_ceiling_basis", "declared")
        if ceiling_basis not in BASES:
            raise LedgerSpecError(f"{field}.gain_ceiling_basis: expected one of {list(BASES)}")
        if ceiling is None and "gain_ceiling_basis" in spec:
            raise LedgerSpecError(f"{field}.gain_ceiling_basis: given without max_gain_per_period_k")
        ceiling_units = None
        if ceiling is not None:
            ceiling_units = to_units(_wrap(_dec, ceiling, f"{field}.max_gain_per_period_k"),
                                     f"{field}.max_gain_per_period_k")
        site_id = spec.get("site_id")
        nodes[node_id] = {
            "id": node_id,
            "name": _wrap(_text, spec.get("name"), f"{field}.name", required=False),
            "basin": basin,
            "kind": kind,
            "condition_class": _wrap(_int, spec.get("condition_class"),
                                     f"{field}.condition_class", 1, 5),
            "site_id": _wrap(_text, site_id, f"{field}.site_id", max_len=120)
            if site_id is not None else None,
            "baseline_units": to_units(_wrap(_dec, spec.get("baseline_k"), f"{field}.baseline_k"),
                                       f"{field}.baseline_k"),
            "replacement_periods": _wrap(_int, spec.get("replacement_periods"),
                                         f"{field}.replacement_periods", 0, 1_000_000),
            "replacement_basis": replacement_basis,
            "max_gain_per_period_units": ceiling_units,
            "gain_ceiling_basis": ceiling_basis if ceiling is not None else None,
        }

    calendar = None
    if data.get("calendar") is not None:
        cal = _wrap(_obj, data["calendar"], "calendar")
        _wrap(_only, cal, {"start", "period_months"}, "calendar")
        try:
            start = date.fromisoformat(_wrap(_text, cal.get("start"), "calendar.start", max_len=10))
        except ValueError as exc:
            raise LedgerSpecError("calendar.start: expected an ISO date YYYY-MM-DD") from exc
        calendar = {"start": start.isoformat(),
                    "period_months": _wrap(_int, cal.get("period_months"),
                                           "calendar.period_months", 1, 120)}

    return {
        "schema": LEDGER_SCHEMA,
        "ledger_id": _wrap(_text, data.get("ledger_id"), "ledger_id", max_len=120),
        "name": _wrap(_text, data.get("name"), "name", required=False),
        "horizon_periods": horizon,
        "period_label": _wrap(_text, data.get("period_label", "period"), "period_label", max_len=40),
        "reserve_bps": _wrap(_int, data.get("reserve_bps", DEFAULT_RESERVE_BPS), "reserve_bps",
                             0, 10_000),
        "calendar": calendar,
        "basins": [basins[key] for key in sorted(basins)],
        "nodes": [nodes[key] for key in sorted(nodes)],
    }


__all__ = ["DEFAULT_RESERVE_BPS", "LEDGER_NOTICE", "LedgerSpecError", "UNITS_PER_COMPLEXITY_HA",
           "normalize_ledger", "to_units"]
