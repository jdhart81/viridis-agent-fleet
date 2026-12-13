"""Measures that sit beside the Standing Ledger. None of them changes K (``vef-method``).

* :func:`distinct_complexity` discounts spatial redundancy: area counts only for what it
  adds that is not already present. A thousand identical hectares add nothing beyond the
  first; fully distinct patches add in full. Status: v0.1 convention, diagnostic only.
* :func:`replacement_periods_from_bound` restates the intelligence bound as a minimum time
  to rebuild lost complexity. Status: conjecture.
* :func:`flow_diagnostics` measures how much of a network's throughput recirculates
  (Finn 1976) and where the network sits between brittle efficiency and stagnant
  redundancy (Ulanowicz et al. 2009). Status: published methods, used as diagnostics.

All arithmetic is pinned Decimal, like the valuation core.
"""

from __future__ import annotations

from decimal import ROUND_CEILING, Decimal
from typing import Any

from .._decimal import ONE, ZERO, ln, pinned, publish, quantize_input
from ..canonical import to_canonical_data
from ..constants import CONJECTURE_LABEL
from .schema import LedgerSpecError

MAX_ITEMS = 300
E = Decimal(1).exp


def _dec(value: Any, field: str) -> Decimal:
    try:
        return quantize_input(value, field=field)
    except ValueError as exc:
        raise LedgerSpecError(str(exc)) from exc


def _id(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 120:
        raise LedgerSpecError(f"{field}: expected a non-empty string of at most 120 characters")
    return value.strip()


@pinned
def distinct_complexity(patches: Any, similarities: Any = None) -> dict[str, Any]:
    """Complexity net of spatial redundancy.

    ``patches``: ``[{"id", "k"}]`` (complexity-hectares). ``similarities``:
    ``[{"a", "b", "similarity"}]`` with similarity in [0, 1] (1 = the same composition and
    structure, 0 = nothing shared). A pair that is not listed counts as fully similar,
    so redundancy has to be ruled out with evidence and is never assumed away.

    Patches are taken in order of decreasing K (ties by id). Each contributes
    ``k x (1 - s)``, where ``s`` is its highest similarity to any patch already counted:

        K_distinct = sum_i k_i (1 - max_{j before i} s_ij)

    So ``max k <= K_distinct <= sum k``; identical copies add nothing; fully distinct
    patches add in full. The measure is not proven monotone under arbitrary similarity
    data, which is why it is a diagnostic and is not wired into K.
    """
    if not isinstance(patches, list) or not patches:
        raise LedgerSpecError("patches: expected a non-empty list")
    if len(patches) > MAX_ITEMS:
        raise LedgerSpecError(f"patches: at most {MAX_ITEMS}")
    values: dict[str, Decimal] = {}
    for index, raw in enumerate(to_canonical_data(patches)):
        field = f"patches[{index}]"
        if not isinstance(raw, dict) or set(raw) - {"id", "k"}:
            raise LedgerSpecError(f"{field}: expected an object with 'id' and 'k'")
        patch_id = _id(raw.get("id"), f"{field}.id")
        if patch_id in values:
            raise LedgerSpecError(f"{field}.id: duplicate patch id {patch_id!r}")
        k = _dec(raw.get("k"), f"{field}.k")
        if k < ZERO:
            raise LedgerSpecError(f"{field}.k: must not be negative")
        values[patch_id] = k
    pair: dict[tuple[str, str], Decimal] = {}
    for index, raw in enumerate(to_canonical_data(similarities or [])):
        field = f"similarities[{index}]"
        if not isinstance(raw, dict) or set(raw) - {"a", "b", "similarity"}:
            raise LedgerSpecError(f"{field}: expected an object with 'a', 'b' and 'similarity'")
        a, b = _id(raw.get("a"), f"{field}.a"), _id(raw.get("b"), f"{field}.b")
        if a not in values or b not in values or a == b:
            raise LedgerSpecError(f"{field}: 'a' and 'b' must be two different known patches")
        s = _dec(raw.get("similarity"), f"{field}.similarity")
        if not ZERO <= s <= ONE:
            raise LedgerSpecError(f"{field}.similarity: must be between 0 and 1")
        key = (min(a, b), max(a, b))
        if key in pair:
            raise LedgerSpecError(f"{field}: pair {key} listed twice")
        pair[key] = s
    order = sorted(values, key=lambda patch_id: (-values[patch_id], patch_id))
    total = ZERO
    rows = []
    assumed = 0
    for position, patch_id in enumerate(order):
        highest = ZERO
        for earlier in order[:position]:
            key = (min(patch_id, earlier), max(patch_id, earlier))
            if key not in pair:
                assumed += 1
            highest = max(highest, pair.get(key, ONE))
        contribution = values[patch_id] * (ONE - highest)
        total += contribution
        rows.append({"id": patch_id, "k": values[patch_id], "novelty": publish(ONE - highest),
                     "distinct_k": publish(contribution)})
    gross = sum(values.values(), ZERO)
    warnings = []
    if assumed:
        warnings.append(f"{assumed} pair(s) had no similarity given and were counted as fully "
                        "similar (redundant).")
    return to_canonical_data({
        "distinct_complexity": publish(total),
        "gross_complexity": publish(gross),
        "redundancy_fraction": publish((gross - total) / gross) if gross > ZERO else ZERO,
        "units": "complexity-ha",
        "formula": "K_distinct = sum_i k_i (1 - max_{j before i} s_ij), patches by decreasing k",
        "status": "v0.1 method convention (diagnostic; not part of K)",
        "patches": rows,
        "warnings": warnings,
    })


@pinned
def replacement_periods_from_bound(information_bits: Any, capacity_bits_per_s: Any,
                                   period_seconds: Any) -> dict[str, Any]:
    """Minimum number of periods to rebuild ``information_bits`` at ``capacity_bits_per_s``.

    If the complexity capacity C is the highest rate at which a site can hold structured
    information (the intelligence bound, a conjecture), then complexity worth I bits cannot
    be rebuilt in less than I / C seconds. Use the result as a node's
    ``replacement_periods`` with ``replacement_basis: "intelligence_bound"``.
    """
    information = _dec(information_bits, "information_bits")
    capacity = _dec(capacity_bits_per_s, "capacity_bits_per_s")
    seconds = _dec(period_seconds, "period_seconds")
    if information < ZERO:
        raise LedgerSpecError("information_bits: must not be negative")
    if capacity <= ZERO or seconds <= ZERO:
        raise LedgerSpecError("capacity_bits_per_s and period_seconds must be positive")
    periods = int((information / (capacity * seconds)).to_integral_value(rounding=ROUND_CEILING))
    return {
        "value": periods,
        "units": "periods",
        "formula": "ceil(I / (C x period_seconds))",
        "inputs": {"information_bits": information, "capacity_bits_per_s": capacity,
                   "period_seconds": seconds},
        "status": CONJECTURE_LABEL,
        "notes": ("Derived from the intelligence bound, which is a conjecture when applied to "
                  "ecosystems. The information content I of a site is itself an input the "
                  "method does not yet define."),
    }


def _solve_diagonal_of_inverse(matrix: list[list[Decimal]]) -> list[Decimal] | None:
    """Diagonal of the inverse by Gauss-Jordan with partial pivoting; None if singular."""
    n = len(matrix)
    aug = [row[:] + [ONE if i == j else ZERO for j in range(n)] for i, row in enumerate(matrix)]
    tiny = Decimal("1E-30")
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: (abs(aug[r][col]), -r))
        if abs(aug[pivot][col]) < tiny:
            return None
        aug[col], aug[pivot] = aug[pivot], aug[col]
        scale = aug[col][col]
        aug[col] = [value / scale for value in aug[col]]
        for row in range(n):
            if row != col and aug[row][col] != ZERO:
                factor = aug[row][col]
                aug[row] = [value - factor * other for value, other in zip(aug[row], aug[col])]
    return [aug[i][n + i] for i in range(n)]


@pinned
def flow_diagnostics(network: Any) -> dict[str, Any]:
    """Cycling and robustness of a flow network (any one unit: W, kg/yr, currency/yr).

    ``network``: ``{"unit": str, "nodes": [ids], "flows": [{"from", "to", "value"}],
    "inputs": {id: value}, "outputs": {id: value}}``. ``inputs`` enter from outside the
    network; ``outputs`` leave it (exports and dissipation).

    * Finn cycling index: with T_i the outflow of node i (internal plus boundary),
      G_ij = f_ij / T_i and N = (I - G)^-1, the recycled share of node i's throughflow is
      (N_ii - 1) / N_ii and FCI = sum_i T_i (N_ii - 1) / N_ii / sum_i T_i. A chain scores
      0; a loop that leaks little scores close to 1.
    * Degree of order a = AMI / H over all flows including the boundary, and
      robustness R = -e a ln a, which peaks at 1 when a = 1/e (Ulanowicz et al. 2009).
    """
    if not isinstance(network, dict):
        raise LedgerSpecError("network: expected an object")
    data = to_canonical_data(network)
    extra = sorted(set(data) - {"unit", "nodes", "flows", "inputs", "outputs"})
    if extra:
        raise LedgerSpecError(f"network: unknown key(s) {extra}")
    ids = data.get("nodes")
    if not isinstance(ids, list) or not ids or len(ids) > MAX_ITEMS:
        raise LedgerSpecError(f"nodes: expected a list of 1 to {MAX_ITEMS} ids")
    ids = [_id(value, f"nodes[{i}]") for i, value in enumerate(ids)]
    if len(set(ids)) != len(ids):
        raise LedgerSpecError("nodes: duplicate id")
    order = sorted(ids)
    position = {node_id: index for index, node_id in enumerate(order)}
    n = len(order)
    flow = [[ZERO] * n for _ in range(n)]
    flows = data.get("flows", [])
    if not isinstance(flows, list):
        raise LedgerSpecError("flows: expected a list")
    for index, raw in enumerate(flows):
        field = f"flows[{index}]"
        if not isinstance(raw, dict) or set(raw) - {"from", "to", "value"}:
            raise LedgerSpecError(f"{field}: expected an object with 'from', 'to' and 'value'")
        if raw.get("from") not in position or raw.get("to") not in position:
            raise LedgerSpecError(f"{field}: unknown node")
        if raw["from"] == raw["to"]:
            raise LedgerSpecError(f"{field}: a flow from a node to itself is not allowed")
        value = _dec(raw.get("value"), f"{field}.value")
        if value < ZERO:
            raise LedgerSpecError(f"{field}.value: must not be negative")
        flow[position[raw["from"]]][position[raw["to"]]] += value

    def boundary(name: str) -> list[Decimal]:
        raw = data.get(name, {})
        if not isinstance(raw, dict):
            raise LedgerSpecError(f"{name}: expected an object of node id to value")
        out = [ZERO] * n
        for node_id, value in raw.items():
            if node_id not in position:
                raise LedgerSpecError(f"{name}: unknown node {node_id!r}")
            amount = _dec(value, f"{name}.{node_id}")
            if amount < ZERO:
                raise LedgerSpecError(f"{name}.{node_id}: must not be negative")
            out[position[node_id]] = amount
        return out

    inputs, outputs = boundary("inputs"), boundary("outputs")
    out_through = [sum(flow[i], ZERO) + outputs[i] for i in range(n)]
    in_through = [sum((flow[j][i] for j in range(n)), ZERO) + inputs[i] for i in range(n)]
    total_through = sum(out_through, ZERO)
    internal = sum((sum(row, ZERO) for row in flow), ZERO)
    warnings: list[str] = []
    imbalance = max((abs(a - b) for a, b in zip(in_through, out_through)), default=ZERO)
    if total_through > ZERO and imbalance > total_through * Decimal("0.001"):
        warnings.append("Node inflows and outflows differ by more than 0.1 % of total "
                        "throughflow: the network is not at steady state, so the cycling index "
                        "is approximate.")

    cycling = None
    if total_through > ZERO:
        matrix = [[(ONE if i == j else ZERO)
                   - (flow[i][j] / out_through[i] if out_through[i] > ZERO else ZERO)
                   for j in range(n)] for i in range(n)]
        diagonal = _solve_diagonal_of_inverse(matrix)
        if diagonal is None:
            warnings.append("The network has a loop with no way out, so the cycling index is "
                            "undefined.")
        else:
            cycled = sum((out_through[i] * (diagonal[i] - ONE) / diagonal[i]
                          for i in range(n) if diagonal[i] > ZERO), ZERO)
            cycling = publish(max(ZERO, min(ONE, cycled / total_through)))

    # Ascendency over internal and boundary flows (boundary treated as one source and one sink).
    size = n + 1
    table = [[ZERO] * size for _ in range(size)]
    for i in range(n):
        for j in range(n):
            table[i][j] = flow[i][j]
        table[i][n] = outputs[i]
        table[n][i] = inputs[i]
    grand = sum((sum(row, ZERO) for row in table), ZERO)
    order_degree = robustness = None
    if grand > ZERO:
        row_sum = [sum(row, ZERO) for row in table]
        col_sum = [sum((table[i][j] for i in range(size)), ZERO) for j in range(size)]
        ami = entropy = ZERO
        for i in range(size):
            for j in range(size):
                t = table[i][j]
                if t > ZERO:
                    ami += (t / grand) * ln(t * grand / (row_sum[i] * col_sum[j]))
                    entropy -= (t / grand) * ln(t / grand)
        if entropy > ZERO:
            a = max(ZERO, min(ONE, ami / entropy))
            order_degree = publish(a)
            robustness = publish(-E() * a * ln(a)) if ZERO < a < ONE else ZERO
    return to_canonical_data({
        "unit": data.get("unit", "units") if isinstance(data.get("unit", "units"), str) else "units",
        "total_throughflow": publish(total_through),
        "internal_flow": publish(internal),
        "finn_cycling_index": cycling,
        "degree_of_order": order_degree,
        "robustness": robustness,
        "status": "published methods (Finn 1976; Ulanowicz et al. 2009), used as diagnostics",
        "reading": ("finn_cycling_index: share of throughflow that recirculates (0 = linear chain). "
                    "robustness: 1 at the balance of efficiency and redundancy (a = 1/e); it falls "
                    "toward 0 as the network becomes either brittle (a near 1) or disordered "
                    "(a near 0)."),
        "warnings": warnings,
    })
