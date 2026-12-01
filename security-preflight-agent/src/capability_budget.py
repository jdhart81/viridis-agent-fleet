"""Capability budget: Shannon upper bounds on information a tool can emit per call.

Per call: Shannon counting bound (SHANNON-COUNT), information <= log2 |valid outputs|.
Per minute: IB Lemma 1 (IB-L1, data-processing bound) gives rate * bits per call.
All quantities are in bits and every dict carries ``units: "bits"``.

Invariants (tests in tests/test_capability_budget.py):
  S1  every information quantity is in bits with a units field; the only
      nats->bits conversion is ``nats_to_bits`` (one division by ln 2).
  S2  for any finite schema, bound >= log2(count of valid outputs);
      enum n is exactly log2 n; an unbounded schema never yields a number.

Rules (from the v1 spec):
  const 0; boolean 1; null 0; enum n -> log2 n; integer [a,b] -> log2(b-a+1);
  number 64; string maxLength L -> 21L + log2(L+1);
  array maxItems k of item x -> k*x + log2(k+1);
  object -> sum(properties) + 1 per optional property;
  anyOf/oneOf m -> log2 m + max(branch).
  No schema / anything unbounded -> None (unbounded).

Soundness deviation (flagged): an object that does not set
``additionalProperties: false`` admits arbitrarily many extra keys, so its
output set is infinite. It is reported as unbounded rather than summing only
the declared properties, otherwise S2 would be false for real schemas.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence

UNITS = "bits"
BITS_PER_CODE_POINT = 21  # 0x10FFFF + 1 = 1,114,112 < 2^21
NUMBER_BITS = 64  # IEEE-754 double
_LN2 = math.log(2.0)


def nats_to_bits(nats: float) -> float:
    """The single nats->bits conversion in this package (divides by ln 2 once)."""
    return nats / _LN2


Bound = Optional[float]  # None == unbounded


def schema_bits(schema: Any, _defs: Optional[Mapping[str, Any]] = None,
                _stack: tuple = ()) -> Bound:
    """Upper bound in bits on one value valid under ``schema``; None if unbounded."""
    if schema is None or schema is True:
        return None
    if schema is False:
        return 0.0  # no valid value; contributes nothing
    if not isinstance(schema, Mapping):
        return None
    if _defs is None:
        _defs = {**schema.get("definitions", {}), **schema.get("$defs", {})}

    if "$ref" in schema:
        ref = schema["$ref"]
        for prefix in ("#/$defs/", "#/definitions/"):
            if isinstance(ref, str) and ref.startswith(prefix):
                name = ref[len(prefix):]
                if name in _stack or name not in _defs:
                    return None  # recursive or unresolved -> unbounded
                return schema_bits(_defs[name], _defs, _stack + (name,))
        return None

    if "const" in schema:
        return 0.0
    if "enum" in schema:
        n = len(schema["enum"])
        if n == 0:
            return 0.0
        return math.log2(n)

    for key in ("anyOf", "oneOf"):
        if key in schema:
            branches = schema[key]
            sub = [schema_bits(b, _defs, _stack) for b in branches]
            if not sub or any(b is None for b in sub):
                return None
            return math.log2(len(sub)) + max(sub)

    if "allOf" in schema:
        sub = [schema_bits(b, _defs, _stack) for b in schema["allOf"]]
        bounded = [b for b in sub if b is not None]
        # The intersection is contained in each branch, so any bounded branch bounds it.
        return min(bounded) if bounded else None

    t = schema.get("type")
    if isinstance(t, list):
        branches = [{**schema, "type": one} for one in t]
        sub = [schema_bits(b, _defs, _stack) for b in branches]
        if not sub or any(b is None for b in sub):
            return None
        return math.log2(len(sub)) + max(sub)

    if t == "null":
        return 0.0
    if t == "boolean":
        return 1.0
    if t == "integer":
        lo = _int_lower(schema)
        hi = _int_upper(schema)
        if lo is None or hi is None:
            return None
        if hi < lo:
            return 0.0
        return math.log2(hi - lo + 1)
    if t == "number":
        return float(NUMBER_BITS)
    if t == "string":
        L = schema.get("maxLength")
        if not isinstance(L, int) or isinstance(L, bool) or L < 0:
            return None
        return BITS_PER_CODE_POINT * L + math.log2(L + 1)
    if t == "array":
        k = schema.get("maxItems")
        if not isinstance(k, int) or isinstance(k, bool) or k < 0:
            return None
        if k == 0:
            return 0.0
        x = schema_bits(schema.get("items"), _defs, _stack)
        if x is None:
            return None
        return k * x + math.log2(k + 1)
    if t == "object":
        if schema.get("additionalProperties", True) is not False:
            return None
        if schema.get("patternProperties"):
            return None
        props = schema.get("properties", {}) or {}
        required = set(schema.get("required", []) or [])
        total = 0.0
        for name, sub in props.items():
            b = schema_bits(sub, _defs, _stack)
            if b is None:
                return None
            total += b + (0.0 if name in required else 1.0)
        return total
    return None


def _int_lower(s: Mapping[str, Any]) -> Optional[int]:
    if isinstance(s.get("minimum"), (int, float)) and not isinstance(s.get("minimum"), bool):
        return math.ceil(s["minimum"])
    if isinstance(s.get("exclusiveMinimum"), (int, float)):
        return math.floor(s["exclusiveMinimum"]) + 1
    return None


def _int_upper(s: Mapping[str, Any]) -> Optional[int]:
    if isinstance(s.get("maximum"), (int, float)) and not isinstance(s.get("maximum"), bool):
        return math.floor(s["maximum"])
    if isinstance(s.get("exclusiveMaximum"), (int, float)):
        return math.ceil(s["exclusiveMaximum"]) - 1
    return None


def side_effect_class(annotations: Optional[Mapping[str, Any]]) -> str:
    """none | irreversible | external | local | unknown (explicit hints only)."""
    if not annotations:
        return "unknown"
    if annotations.get("readOnlyHint") is True:
        return "none"
    if annotations.get("destructiveHint") is True:
        return "irreversible"
    if annotations.get("openWorldHint") is True:
        return "external"
    return "local"


def tool_budget(tool: Mapping[str, Any],
                declared_rate_per_min: Optional[float] = None) -> Dict[str, Any]:
    bits = schema_bits(tool.get("outputSchema")) if tool.get("outputSchema") is not None else None
    unbounded = bits is None
    rate = declared_rate_per_min
    per_min = None if (unbounded or rate is None) else bits * rate
    return {
        "read_bits_per_call_max": None if unbounded else bits,
        "unbounded": unbounded,
        "side_effect_class": side_effect_class(tool.get("annotations")),
        "declared_rate_per_min": rate,
        "bits_per_min_max": per_min,
        "units": UNITS,
    }


def unbounded_finding(tool_name: str, budget: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    if not budget["unbounded"]:
        return None
    return {
        "id": "unbounded-information-egress",
        "title": "unbounded information egress",
        "tool": tool_name,
        "severity": "low" if budget["side_effect_class"] == "none" else "medium",
        "detail": "No outputSchema, or the schema admits unboundedly many outputs; "
                  "no Shannon counting bound can be computed for this tool.",
        "backed_by": ["SHANNON-COUNT"],
    }


def server_budget(tools: Sequence[Mapping[str, Any]],
                  rates: Optional[Mapping[str, float]] = None) -> Dict[str, Any]:
    """Per-tool budgets, the server aggregate, and unbounded-egress findings."""
    rates = rates or {}
    per_tool: Dict[str, Dict[str, Any]] = {}
    findings: List[Dict[str, Any]] = []
    for tool in tools:
        name = tool.get("name", "")
        b = tool_budget(tool, rates.get(name))
        per_tool[name] = b
        f = unbounded_finding(name, b)
        if f:
            findings.append(f)
    any_unbounded = any(b["unbounded"] for b in per_tool.values())
    bounded = [b["read_bits_per_call_max"] for b in per_tool.values() if not b["unbounded"]]
    per_min = [b["bits_per_min_max"] for b in per_tool.values()]
    aggregate = {
        "tools": len(per_tool),
        "unbounded_tools": sum(1 for b in per_tool.values() if b["unbounded"]),
        "unbounded": any_unbounded,
        "read_bits_per_call_max": None if (any_unbounded or not bounded) else max(bounded),
        "bits_per_min_max": None if (any_unbounded or not per_min or any(p is None for p in per_min))
        else sum(per_min),
        "units": UNITS,
        "backed_by": ["SHANNON-COUNT", "IB-L1"],
    }
    return {"tools": per_tool, "server": aggregate, "findings": findings}
