"""Economic node readings from public data (method ``vef-econ/0.1``, status: draft).

The Standing Ledger accepts economic nodes (a town's economy, a farm, a mill), but until now
it had no way to read them. This module gives one reading from free public data:

**Effective number of sectors.** For one place, take the count of business establishments
in each 2-digit NAICS sector from the US Census Bureau's ZIP Business Patterns (ZBP). The
reading is the Hill number of order 1 (the exponential of Shannon entropy) of those counts:
the number of equally sized sectors that would give the same diversity. A one-industry town
reads near 1; an economy spread evenly over 14 sectors reads 14.

**One suppression rule for every year.** From 2018 the Census Bureau withholds detail for
small cells, so a raw count of sectors falls sharply in 2018 in small places although
nothing happened. Here a sector counts on its own only if it has at least
``MIN_ESTABLISHMENTS`` establishments that year; every other establishment (smaller
sectors and anything withheld) goes into one pooled group. Applied to every year, this
makes 2012 comparable with 2023.

What the reading is not: it counts kinds of business, not their size, wages, ownership or
resilience, and it says nothing about ecological complexity. Its unit is "effective
sectors", not complexity-hectares. Economic and ecological readings sit in one ledger but
never offset each other in the direction that matters: economic gain never answers for an
ecological shortfall (rule L5, ``economic_cannot_cover_ecological`` in the Lean file).

Pure and deterministic (Decimal arithmetic, 34 digits): rows in, numbers out. Reading the Census files is the caller's job.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from typing import Any

ECON_METHOD = "vef-econ/0.1"
ECON_STATUS = "draft"
MIN_ESTABLISHMENTS = 3
ECON_NOTICE = ("DRAFT METHOD. Effective number of 2-digit NAICS sectors by establishment count "
               "(US Census ZIP Business Patterns), with one suppression rule for every year. It "
               "measures the variety of business kinds only: not size, wages, ownership or "
               "resilience, and nothing ecological. Unit: effective sectors.")


class EconomicDataError(ValueError):
    pass


def _clean(value: Any) -> str:
    return str(value).strip().strip('"')


def zbp_reading(rows: Iterable[Mapping[str, Any]], zip_code: str,
                min_establishments: int = MIN_ESTABLISHMENTS) -> dict[str, Any]:
    """Effective number of sectors for one ZIP code from ZBP detail rows.

    ``rows`` are dicts with at least ``zip``, ``naics`` and ``est`` (the ZBP detail file's
    columns). The total row has NAICS ``------``; 2-digit sector rows look like ``23----``.
    """
    zip_code = _clean(zip_code)
    total = None
    sectors: dict[str, int] = {}
    for row in rows:
        if _clean(row.get("zip")) != zip_code:
            continue
        naics = _clean(row.get("naics"))
        try:
            est = int(_clean(row.get("est")))
        except ValueError as exc:
            raise EconomicDataError(f"ZIP {zip_code}, NAICS {naics}: est is not a count") from exc
        if naics == "------":
            total = est
        elif len(naics) == 6 and naics.endswith("----") and naics[:2].isdigit():
            sectors[naics[:2]] = sectors.get(naics[:2], 0) + est
    if total is None or total <= 0:
        raise EconomicDataError(f"ZIP {zip_code}: no total establishment row")
    if sum(sectors.values()) > total:
        raise EconomicDataError(f"ZIP {zip_code}: sector counts exceed the total")
    kept = {s: n for s, n in sorted(sectors.items()) if n >= min_establishments}
    pooled = total - sum(kept.values())
    groups = list(kept.values()) + ([pooled] if pooled > 0 else [])
    with localcontext() as ctx:
        ctx.prec = 34
        t = Decimal(total)
        entropy = -sum((Decimal(n) / t) * (Decimal(n) / t).ln() for n in groups)
        effective = entropy.exp().quantize(Decimal("0.001"), rounding=ROUND_HALF_EVEN)
    return {
        "method": ECON_METHOD,
        "status": ECON_STATUS,
        "zip": zip_code,
        "establishments": total,
        "sectors_kept": len(kept),
        "pooled_establishments": pooled,
        "min_establishments": min_establishments,
        "effective_sectors": effective,
        "unit": "effective sectors",
        "notice": ECON_NOTICE,
    }
