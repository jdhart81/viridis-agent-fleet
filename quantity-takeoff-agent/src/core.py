"""Deterministic, source-linked construction material takeoffs.

QT1  All geometry and quantity arithmetic is Decimal; exact and purchase
     quantities are distinct.
QT2  Waste is an explicit bundled default or an explicitly recorded override.
QT3  Geometry is positive, finite, and carries an explicit unit system.
QT4  Every line exposes its formula, operands, constants, and source IDs.
QT5  Units convert only through the bundled conversion table.
QT6  Unknown assemblies/materials and missing dimensions fail closed.
QT7  Purchase quantities round conservatively to a recorded increment.
QT8  Canonical inputs, pack lineage, and results form a reproducible audit hash.
QT9  Assembly, trade, and grand rollups conserve independently by unit.
QT11 A dimension written as one "<number> <unit>" string ("20 ft", "4in") is
     read as {value, unit} only when the unit names a unit of that dimension's
     own conversion group; a second unit given for it must name the same pack
     unit. Anything else (no unit, ' or ", "20 ft 6 in") fails as before.
QT12 An item that states no unit_system anywhere takes it from its own
     dimensions' explicit units, only when every one of them that names a pack
     unit belongs to the same pack unit system; geometry then records
     unit_system_basis "dimension_units". A stated unit_system is never
     overridden; mixed systems, or no unit-bearing dimension, fail as before.
     unit_system feeds no arithmetic: every conversion uses each dimension's
     own unit (QT5), so quantities equal the same item with it stated.
QT14 A size with one comma that fits two readings ("1,200 m": 1200 m or 1.2 m)
     is refused with a question that names both and no example of either, so
     a reading is never picked for the caller.
QT15 Finishes (tile, flooring, trim, cabinets) use only sizes the caller
     gives: tile size, box coverage and stock length are never assumed. Tile
     joints are ignored, so a count is never lowered for grout. Cabinets are
     linear feet of run, never a count of cabinets. Openings wider than the
     run are refused.
QT16 A dimension named with its unit as a suffix ("length_ft": 20,
     "thickness_in": 4, "area_sq_ft": 500) is read as that dimension with
     that unit ({"value": 20, "unit": "ft"}) only when the name before the
     suffix is a pack dimension (required or optional), the full name is
     not, and the suffix names a
     pack unit in exactly one conversion group. The same dimension sent both
     ways, or a mapped unit that disagrees, is refused, never picked. The
     names read are recorded in geometry.dimension_names_read. When
     unit_system still cannot be determined, the refusal names the dimensions
     that carry no unit, so one retry can succeed. unit_system spellings are
     read case-insensitively ("Imperial", "Metric").
QT17 A dimension's unit sent beside it as "<name>_unit" ("length": 20,
     "length_unit": "ft") is read as {"value": 20, "unit": "ft"} only when
     <name> is a pack dimension sent as a plain number or text, the full
     name is not a pack dimension, and the unit names a pack unit. A second
     unit for the same dimension that disagrees (dimension_units, or a unit
     inside the value) is refused, never picked. The names read are
     recorded in geometry.dimension_names_read. Unit spellings written with
     underscores ("sq_ft", "square_feet", "cubic_yards") are read as the
     same words with spaces; nothing else about a spelling is loosened.
QT17a The same underscore spellings are read inside the one-string form
     ("500 sq_ft", "3 cubic_yards") exactly as the spaced words (QT11 rules
     otherwise unchanged: the unit must name a unit of the dimension's group).
QT18 An assembly name is read with any case, spaces or hyphens ("Concrete
     Slab", "concrete-slab"), as the plural or singular of a pack name
     ("concrete_slabs", "cabinet"), or as one of the listed spellings that
     name exactly one pack assembly ("gravel_base" -> aggregate_base,
     "footing" -> concrete_footing, "slab_on_grade" -> concrete_slab). The
     line records geometry.assembly_read {sent, read_as}; quantities equal the
     same item sent with the pack name. Any other name stays indeterminate,
     and the reason names up to three closest pack assemblies without
     picking one.
"""

from __future__ import annotations

import hashlib
import re
import json
import logging
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Optional


VERSION = "0.2.0"
DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "material_pack.v0.2.0.json"
_RAW_PACK = DATA_PATH.read_bytes()
PACK = json.loads(_RAW_PACK)
MATERIAL_PACK_SHA256 = hashlib.sha256(_RAW_PACK).hexdigest()
QTY_QUANTUM = Decimal("0.001")
_DERIVED_AUDIT_FIELDS = {"audit_sha256", "notary_payload"}


# FC1: one complete request that computes. The tool description, describe() and
# every failed or empty calculation show this same request, and a test runs it.
EXAMPLE_REQUEST = {
    "items": [
        {
            "id": "slab-1",
            "assembly": "concrete_slab",
            "unit_system": "imperial",
            "dimensions": {
                "length": {
                    "value": "20",
                    "unit": "ft"
                },
                "width": {
                    "value": "30",
                    "unit": "ft"
                },
                "thickness": {
                    "value": "4",
                    "unit": "in"
                }
            }
        }
    ],
    "options": {}
}
FIRST_CALL_HELP = {
    "why": "the request did not produce a determinate result",
    "example_request": EXAMPLE_REQUEST,
    "example_tool": "calculate_takeoff",
    "discover_with": ["list_assemblies", "get_assembly"],
    "note": ("Each item needs assembly, unit_system and dimensions given as {value, unit} objects. list_assemblies names every assembly; get_assembly lists its required dimensions."),
}


# QT10: common spellings of the pack's own units. Each maps to exactly one
# pack key and is used only inside the conversion group that owns that key,
# so an alias never changes which factor is applied (lossless). Ambiguous
# spellings ("ton", "t", "'") are deliberately absent.
UNIT_ALIASES = {
    "length_ft": {
        "ft": ("feet", "foot", "ft.", "lin ft", "linear ft", "linear feet",
               "linear foot"),
        "lf": ("l.f.", "lnft"),
        "in": ("inch", "inches", "in."),
        "yd": ("yard", "yards", "yds"),
        "m": ("meter", "meters", "metre", "metres"),
        "cm": ("centimeter", "centimeters", "centimetre", "centimetres"),
        "mm": ("millimeter", "millimeters", "millimetre", "millimetres"),
    },
    "area_ft2": {
        "ft2": ("sqft", "sq ft", "sq.ft", "sq. ft", "sq. ft.", "sq ft.",
                "square feet", "square foot", "ft^2", "ft²", "feet2",
                "sq feet", "sq foot"),
        "sf": ("s.f.",),
        "yd2": ("sq yd", "sqyd", "sq yds", "square yard", "square yards",
                "yd^2", "yd²"),
        "m2": ("sqm", "sq m", "sq. m", "square meter", "square meters",
               "square metre", "square metres", "m^2", "m²"),
        "cm2": ("sq cm", "square centimeter", "square centimeters",
                "square centimetre", "square centimetres", "cm^2", "cm²"),
    },
    "volume_ft3": {
        "ft3": ("cu ft", "cuft", "cubic feet", "cubic foot", "ft^3", "ft³"),
        "yd3": ("cy", "cu yd", "cuyd", "cubic yard", "cubic yards", "yd^3",
                "yd³"),
        "m3": ("cu m", "cubic meter", "cubic meters", "cubic metre",
               "cubic metres", "m^3", "m³"),
        "liter": ("l", "liters", "litres", "ltr"),
    },
    "mass_lb": {
        "lb": ("lbs", "pound", "pounds", "lb."),
        "short_ton": ("short ton", "short tons", "us ton", "us tons"),
        "kg": ("kgs", "kilogram", "kilograms"),
        "metric_tonne": ("tonne", "tonnes", "metric ton", "metric tons"),
    },
}
# QT10: unit labels that only say "this is a count" (never a dimension).
COUNT_UNITS = frozenset({"", "count", "unitless", "each", "ea", "pcs", "pc",
                         "piece", "pieces", "qty", "number"})


def _canonical_unit(unit: str, group: str) -> Optional[str]:
    """QT10: the pack key a unit spelling names inside one group, or None."""
    table = PACK["unit_conversions"].get(group, {})
    if unit in table:
        return unit
    spelled = " ".join(str(unit).strip().lower().split())
    if spelled in table:
        return spelled
    for key, spellings in UNIT_ALIASES.get(group, {}).items():
        if key in table and spelled in spellings:
            return key
    if "_" in spelled:                                              # QT17
        spaced = " ".join(spelled.replace("_", " ").split())
        if spaced and spaced != spelled:
            return _canonical_unit(spaced, group)
    return None


# QT11: one decimal number, then a unit made of letters, spaces, dots, ^ and
# the superscripts (QT17a: and underscores, so "500 sq_ft" reads as
# "500 sq ft"; the unit must still name a pack unit of the group). Quote marks (feet/inches) are deliberately not accepted.
_NUMBER_UNIT = re.compile(
    r"^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*"
    r"([A-Za-z][A-Za-z0-9 ._\^\u00b2\u00b3]*?)\s*$")


def _split_number_unit(raw: Any, group: str) -> Optional[tuple[str, str]]:
    """QT11: ("20", "ft") for "20 ft" when "ft" is a unit of ``group``."""
    if not isinstance(raw, str):
        return None
    match = _NUMBER_UNIT.match(raw)
    if not match or _canonical_unit(match.group(2), group) is None:
        return None
    return match.group(1), match.group(2)


# QT13: a dimension the engine cannot read is still refused exactly as before
# (same field, same value), but the message says what could not be read and
# gives a corrected {value, unit} example the caller can send back. Nothing
# here is ever used to compute: the example is text in the error only.
_EXAMPLE_UNITS = {"length_ft": ("ft", "m"), "area_ft2": ("ft2", "m2"),
                  "volume_ft3": ("yd3", "m3"), "mass_lb": ("lb", "kg")}
_THOUSANDS = re.compile(r"^\s*(\d{1,3}(?:,\d{3})+(?:\.\d+)?)\s*(.*?)\s*$")
_PLAIN_NUMBER = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*$")
# QT14: one comma, then exactly three digits: thousands or a decimal comma.
# A leading zero ("0,500") cannot start a thousands group, so it is not one.
_TWO_READINGS = re.compile(r"^\s*([1-9]\d{0,2}),(\d{3})(?![\d,.])\s*(.*?)\s*$")
_DECIMAL_COMMA = re.compile(r"^\s*0,(\d{3})(?![\d,.])\s*(.*?)\s*$")
_FEET_INCHES = re.compile(
    r"""^\s*(\d+)\s*(?:'|ft\.?|feet|foot)\s*-?\s*(\d+(?:\.\d+)?)\s*(?:"|''|in\.?|inch|inches)\s*$""",
    re.IGNORECASE)
_FEET_MARK = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*'\s*$")
_INCH_MARK = re.compile(r"""^\s*(\d+(?:\.\d+)?)\s*(?:"|'')\s*$""")


def _example(value: str, unit: str) -> str:
    return json.dumps({"value": value, "unit": unit})


def _which_number_question(name: str, raw: Any, group: str,
                           unit: Optional[str] = None) -> Optional[str]:
    """QT14: the question for a size that fits two readings, else None.

    ``unit`` is a unit given beside the value. If the text itself carries a
    different one, this is not the caller's only problem and None is returned.
    """
    match = _TWO_READINGS.match(raw) if isinstance(raw, str) else None
    if not match:
        return None
    whole, digits, tail = match.groups()
    written = tail if tail and _canonical_unit(tail, group) else None
    if unit is not None:
        if tail and (written is None or
                     _canonical_unit(tail, group) != _canonical_unit(unit, group)):
            return None
        written = written or (unit if _canonical_unit(unit, group) else None)
    label = f" {written}" if written else ""
    thousands, decimal = whole + digits, _plain(Decimal(f"{whole}.{digits}"))
    shown = raw if len(raw) <= 40 else raw[:37] + "..."
    return (f"dimension '{name}' {shown!r} is not read because its comma fits two "
            f"sizes: which one is meant, {thousands}{label} or {decimal}{label}? "
            f"They differ 1,000 times, so check the source instead of guessing, "
            f"then send that number without a comma, "
            + ("with the same unit" if written else "with its unit ("
               + ", ".join(sorted(PACK["unit_conversions"].get(group, {}))) + ")")
            + ", as {value, unit}")


def _unreadable_dimension_message(name: str, raw: Any, group: str) -> str:
    """QT13: why ``raw`` was not read for dimension ``name``, with an example."""
    first, metric = _EXAMPLE_UNITS.get(group, ("ft", "m"))
    units = ", ".join(sorted(PACK["unit_conversions"].get(group, {})))
    if isinstance(raw, (int, float, Decimal)) and not isinstance(raw, bool):
        raw = str(raw)
    text = str(raw)
    shown = text if len(text) <= 40 else text[:37] + "..."
    plain = _PLAIN_NUMBER.match(text)
    if plain:
        number = plain.group(1)
        return (f"dimension '{name}' has no explicit unit: {shown!r} is a number "
                f"without a unit. Send it with its unit, for example "
                f"{_example(number, first)} or {_example(number, metric)}")
    if group == "length_ft":
        both = _FEET_INCHES.match(text)
        if both:
            inches = Decimal(both.group(1)) * 12 + Decimal(both.group(2))
            return (f"dimension '{name}' {shown!r} is not read: send one number and "
                    f"one unit, for example {_example(_plain(inches), 'in')}")
        feet = _FEET_MARK.match(text)
        if feet:
            return (f"dimension '{name}' {shown!r} is not read: foot and inch marks "
                    f"(' and \") are not read; for example "
                    f"{_example(feet.group(1), 'ft')}")
        inch = _INCH_MARK.match(text)
        if inch:
            return (f"dimension '{name}' {shown!r} is not read: foot and inch marks "
                    f"(' and \") are not read; for example "
                    f"{_example(inch.group(1), 'in')}")
    question = _which_number_question(name, text, group)          # QT14
    if question:
        return question
    decimal = _DECIMAL_COMMA.match(text)
    grouped = None if text.lstrip().startswith("0") else _THOUSANDS.match(text)
    if decimal or grouped:
        number = (f"0.{decimal.group(1)}" if decimal
                  else grouped.group(1).replace(",", ""))
        tail = (decimal or grouped).group(2)
        examples = (_example(number, tail) if tail and _canonical_unit(tail, group)
                    else f"{_example(number, first)} or {_example(number, metric)}")
        return (f"dimension '{name}' {shown!r} is not read: write the number "
                f"without commas, for example {examples}")
    return (f"dimension '{name}' {shown!r} is not one number followed by one unit "
            f"this tool reads for {name} ({units}); for example "
            f"{_example('20', first)} or {_example('6', metric)}")


def _unit_system_of(unit: Any) -> Optional[str]:
    """QT12: the pack unit system a unit spelling belongs to, or None."""
    for group in PACK["unit_conversions"]:
        canonical = _canonical_unit(str(unit), group)
        if canonical is None:
            continue
        for system, units in PACK["unit_systems"].items():
            if canonical in units:
                return system
    return None


def _pack_dimension_names() -> frozenset:
    """QT16: every dimension name an assembly in the pack reads."""
    names = set()
    for assembly in PACK["assemblies"].values():
        for entry in ((assembly.get("required_dimensions") or [])
                      + (assembly.get("optional_dimensions") or [])):
            for part in re.split(r"\s+OR\s+|\s+and\s+", str(entry)):
                if part.strip():
                    names.add(part.strip())
    return frozenset(names)


PACK_DIMENSION_NAMES = _pack_dimension_names()


def _suffix_unit(suffix: str) -> Optional[str]:
    """QT16: the unit a name suffix spells, when it names a pack unit in
    exactly one conversion group; else None (never guessed)."""
    spelled = suffix.replace("_", " ")
    hits = {group for group in PACK["unit_conversions"]
            if _canonical_unit(spelled, group) is not None}
    return spelled if len(hits) == 1 else None


def _read_unit_suffixed_names(dimensions: dict,
                              dimension_units: dict) -> tuple[dict, dict]:
    """QT16: {"length_ft": 20} -> {"length": {"value": 20, "unit": "ft"}}.

    Returns the dimensions to use and {sent_name: dimension_name} for each
    name read. Anything that does not fit the rule is left exactly as sent.
    """
    out, read = dict(dimensions), {}
    for key in list(dimensions):
        name = str(key)
        if name in PACK_DIMENSION_NAMES or "_" not in name:
            continue
        value = dimensions[key]
        if isinstance(value, (dict, list, bool)) or value in (None, ""):
            continue
        parts = name.split("_")
        for cut in range(len(parts) - 1, 0, -1):
            base, suffix = "_".join(parts[:cut]), "_".join(parts[cut:])
            if base not in PACK_DIMENSION_NAMES:
                continue
            unit = _suffix_unit(suffix)
            if unit is None:
                break
            if base in dimensions or base in out:
                raise ValidationError(
                    f"dimension '{base}' was sent twice, as '{base}' and as "
                    f"'{name}'; send it once, for example "
                    f"\"{base}\": {{\"value\": \"{value}\", \"unit\": \"{unit}\"}}",
                    name, value, "one value per dimension")
            mapped = dimension_units.get(base)
            if mapped not in (None, ""):
                groups = [g for g in PACK["unit_conversions"]
                          if _canonical_unit(unit, g) is not None]
                if _canonical_unit(str(mapped), groups[0]) != _canonical_unit(unit, groups[0]):
                    raise ValidationError(
                        f"dimension '{name}' names unit '{unit}' but "
                        f"dimension_units maps '{base}' to '{mapped}'; send one unit",
                        name, value, "one unit per dimension")
            out.pop(key)
            out[base] = {"value": value, "unit": unit}
            read[name] = base
            break
    return out, read


# QT18: assembly names as callers write them. Each spelling below names the
# one pack assembly whose formula and material it already means, so reading
# it never changes which factor applies. Spellings that could mean another
# material or method ("shingles", "roofing", "brick", "rebar", "floor",
# "wall_framing", "foundation_wall") are deliberately absent.
ASSEMBLY_ALIASES = {
    "aggregate_base": ("gravel_base", "base_gravel", "aggregate_base_course"),
    "concrete_footing": ("footing", "footer", "concrete_footer", "strip_footing",
                         "continuous_footing"),
    "concrete_slab": ("slab", "slab_on_grade", "concrete_slab_on_grade",
                      "concrete_floor_slab"),
    "cmu_wall": ("cmu", "cmu_block_wall", "concrete_block_wall", "block_wall"),
    "drywall": ("gypsum_board", "gypsum_wallboard"),
    "cabinets": ("cabinetry",),
}
_ASSEMBLY_SPELLINGS = {alias: name for name, spellings in ASSEMBLY_ALIASES.items()
                       for alias in spellings}


def _read_assembly_name(sent: Any) -> tuple[Optional[str], list]:
    """QT18: (pack assembly, []) for a pack name written with any case,
    spaces or hyphens, as a plural or singular of a pack name, or as a listed
    alias; (None, closest pack names) otherwise. Never guesses."""
    if not isinstance(sent, str) or not sent.strip():
        return None, []
    if sent in PACK["assemblies"]:
        return sent, []
    key = re.sub(r"[\s\-]+", "_", sent.strip().lower()).strip("_")
    candidates = [key, _ASSEMBLY_SPELLINGS.get(key)]
    if key.endswith("s"):
        candidates += [key[:-1], _ASSEMBLY_SPELLINGS.get(key[:-1])]
    candidates.append(key + "s")
    for candidate in candidates:
        if candidate and candidate in PACK["assemblies"]:
            return candidate, []
    import difflib  # suggestion ranking only; never feeds a quantity
    pool = sorted(set(PACK["assemblies"]) | set(_ASSEMBLY_SPELLINGS))
    near = []
    for match in difflib.get_close_matches(key, pool, n=6, cutoff=3 / 5):
        name = _ASSEMBLY_SPELLINGS.get(match, match)
        if name not in near:
            near.append(name)
    return None, near[:3]


def _unknown_assembly_reason(sent: Any, near: list) -> str:
    text = f"assembly not in pack {PACK['pack_version']}: {sent}"
    if near:
        text += "; closest pack assemblies: " + ", ".join(near)
    return text + "; list_assemblies names every assembly"


def _read_unit_sibling_names(dimensions: dict,
                             dimension_units: dict) -> tuple[dict, dict, dict]:
    """QT17: {"length": 20, "length_unit": "ft"} -> length {value 20, unit ft}.

    Returns (dimensions, dimension_units, {sent_name: dimension_name}).
    Anything that does not fit the rule is left exactly as sent.
    """
    out, units, read = dict(dimensions), dict(dimension_units), {}
    for key in list(dimensions):
        name = str(key)
        if not name.endswith("_unit") or name in PACK_DIMENSION_NAMES:
            continue
        base = name[:-len("_unit")]
        unit = dimensions[key]
        if base not in PACK_DIMENSION_NAMES or base not in dimensions:
            continue
        if not isinstance(unit, str) or not unit.strip():
            continue
        groups = [g for g in PACK["unit_conversions"]
                  if _canonical_unit(unit, g) is not None]
        if not groups:
            continue
        value = dimensions[base]
        if isinstance(value, (list, bool)) or value in (None, ""):
            continue
        if isinstance(value, dict):
            inner = value.get("unit")
            if inner in (None, ""):
                continue
            if _canonical_unit(str(inner), groups[0]) != _canonical_unit(unit, groups[0]):
                raise ValidationError(
                    f"dimension '{base}' names unit '{inner}' but '{name}' says "
                    f"'{unit}'; send one unit", name, unit, "one unit per dimension")
            out.pop(key)
            read[name] = base
            continue
        mapped = units.get(base)
        if mapped not in (None, "") and (
                _canonical_unit(str(mapped), groups[0]) != _canonical_unit(unit, groups[0])):
            raise ValidationError(
                f"dimension '{name}' names unit '{unit}' but dimension_units maps "
                f"'{base}' to '{mapped}'; send one unit",
                name, unit, "one unit per dimension")
        out.pop(key)
        units[base] = unit
        read[name] = base
    return out, units, read


def _unitless_names(dimensions: dict, dimension_units: dict) -> list:
    """QT16: dimension names sent with no unit of their own or mapped."""
    names = []
    for name, entry in dimensions.items():
        if isinstance(entry, dict):
            if entry.get("unit") or dimension_units.get(name):
                continue
            raw = entry.get("value")
        else:
            if dimension_units.get(name):
                continue
            raw = entry
        if isinstance(raw, str) and any(_split_number_unit(raw, g)
                                        for g in PACK["unit_conversions"]):
            continue
        names.append(str(name))
    return names


def _dimension_unit_spellings(dimensions: dict, dimension_units: dict) -> list:
    """QT12: the units the caller wrote for each dimension, as sent."""
    spellings = []
    for name, entry in dimensions.items():
        raw = entry.get("value") if isinstance(entry, dict) else entry
        if isinstance(entry, dict) and entry.get("unit"):
            spellings.append(entry["unit"])
        elif dimension_units.get(name):
            spellings.append(dimension_units[name])
        if isinstance(raw, str):
            for group in PACK["unit_conversions"]:
                embedded = _split_number_unit(raw, group)
                if embedded:
                    spellings.append(embedded[1])
                    break
    return spellings


def _is_count_unit(unit: Any, name: str) -> bool:
    """QT10: a count's unit may be a count word or the count's own name."""
    spelled = " ".join(str(unit).strip().lower().split())
    return (spelled in COUNT_UNITS or spelled == name
            or spelled == name.rstrip("s") or spelled == name.rstrip("s") + "s")


NO_QUANTITY_ITEMS_NAMED = 5          # NC3: named in the message; all are listed beside it


@dataclass
class AgentConfig:
    name: str = "quantity-takeoff-agent"
    version: str = VERSION
    debug: bool = False


class ValidationError(ValueError):
    def __init__(self, message: str, field: str = "", value: Any = None,
                 constraint: str = ""):
        super().__init__(message)
        self.field = field
        self.value = value
        self.constraint = constraint


_PITCH_SPELLING = re.compile(
    r"^\s*(\d+)(?:\.0+)?\s*(?::|/|-?\s*in\s*-?|\s+on\s+)\s*12(?:\.0+)?\s*(?:pitch)?\s*$",
    re.IGNORECASE)


def _pitch_key(text: str) -> str:
    """QT11: read a rise-per-12 pitch written as 6/12, 6 in 12, 6-in-12 or
    6:12 as the pack's own key "6:12". Only an explicit run of 12 is read;
    bare numbers, degrees, percents and other runs are returned unchanged
    (and so stay indeterminate): nothing is guessed."""
    match = _PITCH_SPELLING.match(text)
    return f"{int(match.group(1))}:12" if match else text


class IndeterminateError(ValueError):
    """A line cannot be calculated without guessing and must be excluded."""

    def __init__(self, message: str, field: str = "", value: Any = None):
        super().__init__(message)
        self.field = field
        self.value = value


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, default=str)


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


def _decimal(value: Any, field: str, *, minimum: Optional[Decimal] = None,
             strictly_positive: bool = False) -> Decimal:
    if value is None or isinstance(value, bool):
        raise ValidationError(f"'{field}' must be a finite decimal", field, value,
                              "finite decimal number")
    try:
        # JSON numeric values are normalized immediately at the boundary. No
        # binary-float operation occurs anywhere in the calculation path.
        result = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValidationError(f"'{field}' must be a finite decimal", field, value,
                              "finite decimal number")
    if not result.is_finite():
        raise ValidationError(f"'{field}' must be finite", field, value, "finite")
    if strictly_positive and result <= 0:
        raise ValidationError(f"'{field}' must be > 0", field, value, "> 0")
    if minimum is not None and result < minimum:
        raise ValidationError(f"'{field}' must be >= {minimum}", field, value,
                              f">= {minimum}")
    return result


def _qty(value: Decimal) -> str:
    return format(value.quantize(QTY_QUANTUM, rounding=ROUND_HALF_UP), "f")


def _plain(value: Decimal) -> str:
    if value == 0:
        return "0"
    return format(value.normalize(), "f")


def _increment_qty(value: Decimal, increment_text: str) -> str:
    places = max(0, -Decimal(increment_text).as_tuple().exponent)
    return f"{value:.{places}f}"


def _validate_pack() -> None:
    source_ids = {source["id"] for source in PACK.get("sources", [])}
    if not PACK.get("pack_version") or not PACK.get("assemblies"):
        raise RuntimeError("QT2/QT4: material pack is missing version or assemblies")
    for source in PACK.get("sources", []):
        if not str(source.get("url", "")).startswith("https://"):
            raise RuntimeError(f"QT4: source {source.get('id')} has no HTTPS URL")
    def validate_source_references(value: Any, path: str = "pack") -> None:
        if isinstance(value, dict):
            for key, nested in value.items():
                nested_path = f"{path}.{key}"
                if key in {"source_id", "unit_conversions_source_id"}:
                    if nested not in source_ids:
                        raise RuntimeError(
                            f"QT4/QT5: {nested_path} has unresolved source {nested}")
                elif key == "source_ids":
                    unknown = set(nested or []) - source_ids
                    if unknown:
                        raise RuntimeError(
                            f"QT4: {nested_path} has unresolved sources {unknown}")
                else:
                    validate_source_references(nested, nested_path)
        elif isinstance(value, list):
            for index, nested in enumerate(value):
                validate_source_references(nested, f"{path}[{index}]")
    validate_source_references({key: value for key, value in PACK.items()
                                if key != "sources"})
    for material, waste in PACK.get("waste_factors", {}).items():
        if waste.get("source_id") not in source_ids:
            raise RuntimeError(f"QT2: {material} waste has unresolved source")
        _decimal(waste.get("percent"), f"waste_factors.{material}.percent",
                 minimum=Decimal("0"))
    for material, rounding in PACK.get("purchase_increments", {}).items():
        if rounding.get("source_id") not in source_ids:
            raise RuntimeError(f"QT7: {material} increment has unresolved source")
        _decimal(rounding.get("quantity"), f"purchase_increments.{material}",
                 strictly_positive=True)
    for assembly, definition in PACK["assemblies"].items():
        unknown = set(definition.get("source_ids", [])) - source_ids
        if unknown:
            raise RuntimeError(f"QT4: {assembly} has unresolved sources {unknown}")
        materials = definition.get("materials") or [definition.get("material")]
        for material in materials:
            if material not in PACK["waste_factors"]:
                raise RuntimeError(f"QT2: {assembly} material {material} lacks waste")
            if material not in PACK["purchase_increments"]:
                raise RuntimeError(f"QT7: {assembly} material {material} lacks increment")


_validate_pack()
_SOURCES = {source["id"]: source for source in PACK["sources"]}


class QuantityTakeoffCore:
    KNOWN_ACTIONS = frozenset({
        "calculate_takeoff", "list_assemblies", "get_assembly",
        "list_material_pack", "get_material_pack", "verify_result",
    })
    READ_ACTIONS = frozenset({
        "list_assemblies", "get_assembly", "list_material_pack",
        "get_material_pack", "verify_result",
    })

    def __init__(self, config: Optional[AgentConfig] = None):
        self.config = config or AgentConfig()
        self.logger = logging.getLogger(self.config.name)
        self.logger.setLevel(logging.DEBUG if self.config.debug else logging.INFO)

    async def health(self) -> dict:
        return {
            "status": "ok",
            "agent": self.config.name,
            "version": self.config.version,
            "timestamp": _now(),
            "checks": {
                "material_pack": PACK["pack_version"],
                "material_pack_sha256": MATERIAL_PACK_SHA256,
                "assemblies": len(PACK["assemblies"]),
                "sources": len(PACK["sources"]),
            },
        }

    def describe(self) -> dict:
        return {
            "example_request": deepcopy(EXAMPLE_REQUEST),
            "name": self.config.name,
            "version": self.config.version,
            "description": ("Deterministic material quantities with explicit waste, "
                            "purchase rounding, pack lineage, and audit hashes."),
            "capabilities": [
                "calculate_takeoff", "list_assemblies", "get_assembly",
                "list_material_pack", "get_material_pack", "verify_result",
            ],
            "inputs": {
                "items": "assemblies with explicit geometry/unit system or supported SmartScale/ProtoGen payloads",
                "options": "takeoff metadata and optional explicit unit declarations",
            },
            "outputs": {
                "line_items": "net, waste-adjusted exact, and purchase quantities",
                "rollups": "unit-resolved assembly, trade, and grand reconciliations",
                "audit_sha256": "content digest for the notary rail",
            },
            "pricing": {"free_calls_per_day": 10, "price_usd_per_call": "0.50",
                        "pay_with": ["card: Stripe credit pack $10/$25/$100 (pay_by_card link in payment_required)",
                                     "card: monthly seat at /seats",
                                     "x402: USDC on Base",
                                     "escrow: escrow_checkout + confirm_escrow_funding"],
                        "future_gtm": "construction B2B seat"},
            "material_pack": {"version": PACK["pack_version"],
                              "sha256": MATERIAL_PACK_SHA256},
            "disclaimer": PACK["disclaimer"],
            "a2a_role": "construction-material-takeoff",
        }

    def _err(self, message: str, *, error_type: str = "Error", field: str = "",
             value: Any = None, constraint: str = "") -> dict:
        return {"status": "error", "error_type": error_type, "field": field,
                "value": value, "constraint": constraint, "message": message,
                "timestamp": _now()}

    async def _paid_preflight(self, payload):
        """NC1: a request the engine refuses, for missing inputs or for a value
        it cannot read, is answered before any quota, credit, seat call or
        x402 payment is spent. The answer is the engine's own error with
        first_call_help, from the engine's own code, so the two cannot differ.
        Anything the engine can answer returns None and takes the normal path."""
        if not isinstance(payload, dict) or payload.get("action") not in {"calculate_takeoff"}:
            return None
        # The class's own process, not an instance wrapper: no gate, no seal.
        answer = await type(self).process(self, dict(payload))
        if isinstance(answer, dict) and answer.get("status") == "error":
            return answer
        return None

    async def _direct_paid_preflight(self, payload):
        """NC3: NC1 for a route that cannot give a payment back (direct x402, A2A).

        The in-band gate returns what paid for an answer that determined nothing
        (NC2). A settled x402 payment cannot be returned that way, so a takeoff
        without one quantity, usually because a size was left out, is refused
        here first. A partial takeoff has quantities the buyer can use: it passes."""
        if not isinstance(payload, dict) or payload.get("action") not in {"calculate_takeoff"}:
            return None
        answer = await type(self).process(self, dict(payload))
        if not isinstance(answer, dict):
            return None
        if answer.get("status") == "error":
            return answer
        data = answer.get("data") or {}
        if data.get("takeoff_status") != "indeterminate":
            return None
        return self._no_quantity_error(data["indeterminate"])

    def _no_quantity_error(self, stuck: list) -> dict:
        """NC3: name each item that stopped the takeoff and every size it needs."""
        named = []
        for item in stuck[:NO_QUANTITY_ITEMS_NAMED]:
            assembly = item["assembly"]
            known = PACK["assemblies"].get(assembly) if isinstance(assembly, str) else None
            text = f"item '{str(item['id'])[:60]}'"
            if known:
                text += f" ({assembly})"
            text += f": {str(item['reason'])[:200]}"
            if known and str(item["reason"]).startswith("missing required dimension"):
                text += f"; {assembly} needs {', '.join(known['required_dimensions'])}"
            named.append(text)
        if len(stuck) > len(named):
            named.append(f"and {len(stuck) - len(named)} more, listed in 'indeterminate'")
        return {
            **self._err(
                "no quantity can be worked out from this request, so it is refused "
                "before payment. " + ". ".join(named) + ". Correct it and send it again",
                error_type="ValidationError", field=stuck[0]["field"],
                value=stuck[0]["value"], constraint="at least one item with a quantity"),
            "takeoff_status": "indeterminate",
            "indeterminate": deepcopy(stuck),
            "first_call_help": deepcopy(FIRST_CALL_HELP),
        }

    async def process(self, input_data: dict) -> dict:
        """FC1: a calculation that fails or computes nothing returns a working example.

        The help sits beside ``data``, never inside it, so audit hashes and
        verify_result are unaffected.
        """
        response = await self._process(input_data)
        if (isinstance(input_data, dict) and input_data.get("action") == "calculate_takeoff"
                and isinstance(response, dict)
                and (response.get("status") != "ok"
                     or (response.get("data") or {}).get("takeoff_status") == "indeterminate")):
            response = {**response, "first_call_help": deepcopy(FIRST_CALL_HELP)}
        return response

    async def _process(self, input_data: dict) -> dict:
        try:
            if not isinstance(input_data, dict):
                raise ValidationError("input must be an object", "input",
                                      type(input_data).__name__, "object")
            action = input_data.get("action")
            if action == "calculate_takeoff":
                items = input_data.get("items")
                options = input_data.get("options", {})
                if items is None:
                    # RQ2: say the argument is missing, and that data sent under
                    # another name is not read (the SDK drops unknown names).
                    raise ValidationError(
                        "missing required argument 'items': send an array of takeoff "
                        "items, each with assembly, unit_system and dimensions; "
                        "arguments under any other name are not read",
                        "items", None, "array")
                if not isinstance(items, list):
                    raise ValidationError("'items' must be an array", "items", items,
                                          "array")
                if not isinstance(options, dict):
                    raise ValidationError("'options' must be an object", "options",
                                          options, "object")
                return {"status": "ok", "data": self.calculate_takeoff(items, options)}
            if action == "list_assemblies":
                return {"status": "ok", "data": self.list_assemblies()}
            if action == "get_assembly":
                return {"status": "ok", "data": self.get_assembly(
                    str(input_data.get("assembly_type", input_data.get("type", ""))))}
            if action == "list_material_pack":
                return {"status": "ok", "data": self.list_material_pack()}
            if action == "get_material_pack":
                return {"status": "ok", "data": self.get_material_pack()}
            if action == "verify_result":
                result = input_data.get("result")
                if not isinstance(result, dict):
                    raise ValidationError("'result' must be an object", "result", result,
                                          "object")
                return {"status": "ok", "data": self.verify_result(result)}
            raise ValidationError(f"unknown action '{action}'", "action", action,
                                  "calculate_takeoff|list_assemblies|get_assembly|"
                                  "list_material_pack|get_material_pack|verify_result")
        except ValidationError as exc:
            return self._err(str(exc), error_type="ValidationError", field=exc.field,
                             value=exc.value, constraint=exc.constraint)
        except Exception as exc:
            self.logger.exception("quantity takeoff process failed")
            return self._err(f"internal error: {exc}", error_type="RuntimeError")

    def list_assemblies(self) -> dict:
        return {
            "version": PACK["pack_version"],
            "sha256": MATERIAL_PACK_SHA256,
            "assemblies": [
                {"type": name, **deepcopy(definition)}
                for name, definition in sorted(PACK["assemblies"].items())
            ],
            "unsupported_policy": f"factor not in pack {PACK['pack_version']}",
            "disclaimer": PACK["disclaimer"],
        }

    def get_assembly(self, assembly_type: str) -> dict:
        read_as, near = _read_assembly_name(assembly_type)              # QT18
        definition = PACK["assemblies"].get(read_as) if read_as else None
        if not definition:
            raise ValidationError(
                _unknown_assembly_reason(assembly_type, near),
                "assembly_type", assembly_type, "bundled assembly type")
        assembly_type = read_as
        source_ids = set(definition.get("source_ids", []))
        materials = definition.get("materials") or [definition.get("material")]
        for material in materials:
            source_ids.add(PACK["waste_factors"][material]["source_id"])
            source_ids.add(PACK["purchase_increments"][material]["source_id"])
        return {
            "type": assembly_type,
            **deepcopy(definition),
            "material_pack": {"version": PACK["pack_version"],
                              "sha256": MATERIAL_PACK_SHA256},
            "waste_factors": {material: deepcopy(PACK["waste_factors"][material])
                              for material in materials},
            "purchase_increments": {
                material: deepcopy(PACK["purchase_increments"][material])
                for material in materials},
            "sources": [deepcopy(_SOURCES[source_id])
                        for source_id in sorted(source_ids)],
            "disclaimer": PACK["disclaimer"],
        }

    def list_material_pack(self) -> dict:
        return {
            "schema_version": PACK["schema_version"],
            "version": PACK["pack_version"],
            "effective_as_of": PACK["effective_as_of"],
            "sha256": MATERIAL_PACK_SHA256,
            "assembly_types": sorted(PACK["assemblies"]),
            "materials": sorted(PACK["waste_factors"]),
            "rebar_sizes": sorted(PACK["rebar_unit_weights_lb_per_ft"]),
            "steel_shapes": sorted(PACK["steel_shapes_lb_per_ft"]),
            "roof_pitches": sorted(PACK["roof_pitch_multipliers"]),
            "source_count": len(PACK["sources"]),
            "disclaimer": PACK["disclaimer"],
        }

    def get_material_pack(self) -> dict:
        return {"material_pack": deepcopy(PACK), "sha256": MATERIAL_PACK_SHA256}

    @staticmethod
    def _normalize_unit_system(value: Any, unitless: Optional[list] = None,
                               mixed: bool = False) -> str:
        aliases = {"imperial": "imperial", "us": "imperial", "US": "imperial",
                   "si": "SI", "SI": "SI", "metric": "SI"}
        normalized = aliases.get(value)
        if not normalized and isinstance(value, str):                   # QT16
            normalized = {"imperial": "imperial", "us": "imperial",
                          "si": "SI", "metric": "SI"}.get(value.strip().lower())
        if not normalized:
            message = "unit_system must be explicit"
            if value in (None, "") and mixed:                           # QT16
                message += (": the dimensions mix imperial and SI units, so state "
                            "unit_system \"imperial\" or \"SI\" on the item")
            elif value in (None, "") and unitless:
                shown = ", ".join(unitless[:6])
                message += (f": no unit_system was stated and these dimensions carry "
                            f"no unit: {shown}. Send each with its unit, for example "
                            f"\"{unitless[0]}\": {{\"value\": \"20\", \"unit\": \"ft\"}}; "
                            f"unit_system is then read from the units (or state "
                            f"unit_system \"imperial\" or \"SI\" and still give each unit)")
            elif value not in (None, ""):
                message += ': use "imperial" or "SI"'
            raise ValidationError(message, "unit_system", value, "imperial|SI")
        return normalized

    @staticmethod
    def _normalize_upstream(payload: dict, provider: str) -> tuple[dict, str]:
        """Normalize only unit-encoded named dimensions from known payloads."""
        provider_lower = provider.lower()
        if "smartscale" in provider_lower and isinstance(payload.get("result"), dict):
            objects = payload["result"].get("objects")
            if isinstance(objects, list):
                if len(objects) != 1 or not isinstance(objects[0], dict):
                    raise IndeterminateError(
                        "SmartScale result must contain exactly one measurement object; selection is required",
                        "smartscale.result.objects", len(objects))
                payload = objects[0]
                object_id = payload.get("id") or payload.get("object_id")
                provider = f"smartscale:{object_id}" if object_id else "smartscale"
        if "protogen" in provider_lower and isinstance(payload.get("design"), dict):
            design = payload["design"]
            design_id = design.get("id") or design.get("design_id")
            payload = design
            provider = f"protogen:{design_id}" if design_id else "protogen"
        candidates = []
        if isinstance(payload.get("dimensions_mm"), dict):
            candidates.append((payload["dimensions_mm"], False))
        if isinstance(payload.get("real_dimensions"), dict):
            candidates.append((payload["real_dimensions"], True))
        if isinstance(payload.get("target_dimensions"), dict):
            candidates.append((payload["target_dimensions"], True))
        if not candidates:
            return {}, provider
        raw, suffixed = candidates[0]
        normalized = {}
        allowed = {"length", "width", "height", "depth", "thickness"}
        for raw_name, value in raw.items():
            name = str(raw_name)
            if suffixed and name.endswith("_mm"):
                name = name[:-3]
            if name in allowed:
                normalized[name] = {"value": value, "unit": "mm"}
        return normalized, provider

    def _geometry_context(self, item: dict, options: dict) -> dict:
        dimensions = item.get("dimensions")
        supplemental_dimensions = (deepcopy(dimensions)
                                   if isinstance(dimensions, dict) else {})
        measurement_source = None
        unit_system = item.get("unit_system") or options.get("unit_system")
        dimension_units = {}
        for candidate in (options.get("dimension_units"), item.get("dimension_units")):
            if isinstance(candidate, dict):
                dimension_units.update(candidate)

        payload = None
        provider = None
        for key, label in (("smartscale", "smartscale"), ("protogen", "protogen"),
                           ("measurement_payload", "measurement_payload"),
                           ("measurement", "measurement")):
            if isinstance(item.get(key), dict):
                payload, provider = item[key], label
                break
        if payload is None and any(key in item for key in
                                   ("dimensions_mm", "real_dimensions",
                                    "target_dimensions")):
            payload = item
            provider = str(item.get("provider") or item.get("source") or "unit_encoded_payload")

        if isinstance(dimensions, dict) and any(key in dimensions for key in
                                                ("dimensions_mm", "real_dimensions",
                                                 "target_dimensions")):
            payload = dimensions
            provider = str(dimensions.get("provider") or dimensions.get("source")
                           or "unit_encoded_dimensions")
            dimensions = None

        if payload is not None:
            upstream, measurement_source = self._normalize_upstream(payload, provider or "upstream")
            if upstream:
                overlap = set(upstream) & set(supplemental_dimensions)
                if overlap:
                    raise ValidationError(
                        "explicit dimensions conflict with upstream measurement fields",
                        "dimensions", sorted(overlap), "supplemental fields only")
                dimensions = {**upstream, **supplemental_dimensions}
                unit_system = "SI"
            elif dimensions is None:
                dimensions = payload.get("dimensions") or payload.get("measurements")
            unit_system = unit_system or payload.get("unit_system")
            if isinstance(payload.get("dimension_units"), dict):
                dimension_units.update(payload["dimension_units"])

        if isinstance(dimensions, dict) and isinstance(dimensions.get("values"), dict):
            unit_system = unit_system or dimensions.get("unit_system")
            if isinstance(dimensions.get("units"), dict):
                dimension_units.update(dimensions["units"])
            dimensions = dimensions["values"]
        if not isinstance(dimensions, dict):
            raise IndeterminateError("missing required dimensions", "dimensions", dimensions)
        unit_system = unit_system or dimensions.get("unit_system")
        dimensions = {key: value for key, value in dimensions.items()
                      if key not in {"unit_system", "units", "values"}}
        dimensions, dimension_units, sibling_read = _read_unit_sibling_names(
            dimensions, dimension_units)                               # QT17
        dimensions, names_read = _read_unit_suffixed_names(            # QT16
            dimensions, dimension_units)
        names_read = {**sibling_read, **names_read}
        basis = None
        systems = set()
        if unit_system in (None, ""):                                  # QT12
            systems = {_unit_system_of(unit) for unit in
                       _dimension_unit_spellings(dimensions, dimension_units)} - {None}
            if len(systems) == 1:
                unit_system, basis = systems.pop(), "dimension_units"
        unit_system = self._normalize_unit_system(
            unit_system, _unitless_names(dimensions, dimension_units),
            mixed=len(systems) > 1)
        ctx = {"dimensions": dimensions, "dimension_units": dimension_units,
               "unit_system": unit_system, "measurement_source": measurement_source,
               "conversions": []}
        if basis:
            ctx["unit_system_basis"] = basis
        if names_read:
            ctx["dimension_names_read"] = names_read
        return ctx

    @staticmethod
    def _convert(value: Decimal, from_unit: str, to_unit: str,
                 group: str) -> Decimal:
        table = PACK["unit_conversions"].get(group, {})
        canonical = _canonical_unit(from_unit, group)
        if canonical is None or to_unit not in table:
            raise ValidationError(
                f"no bundled conversion from {from_unit} to {to_unit}; use one of "
                + ", ".join(sorted(table)), "unit", from_unit,
                f"convertible to {to_unit}")
        return value * Decimal(table[canonical]) / Decimal(table[to_unit])

    def _dim(self, ctx: dict, name: str, to_unit: str, group: str) -> Decimal:
        dimensions = ctx["dimensions"]
        if name not in dimensions or dimensions[name] in (None, ""):
            raise IndeterminateError(f"missing required dimension: {name}", name, None)
        entry = dimensions[name]
        if isinstance(entry, dict):
            embedded = _split_number_unit(entry.get("value"), group)   # QT11
            if embedded and not entry.get("unit"):
                mapped = ctx["dimension_units"].get(name)
                if mapped:     # QT11: a unit mapped for it must agree too
                    raw, unit = self._same_unit(name, embedded, str(mapped), group), str(mapped)
                else:
                    raw, unit = embedded
            else:
                if "value" not in entry or not entry.get("unit"):
                    message = f"dimension '{name}' requires value and unit"
                    if entry.get("value") not in (None, "") and not entry.get("unit"):
                        message += " (" + _unreadable_dimension_message(   # QT13
                            name, entry.get("value"), group) + ")"
                    raise ValidationError(message, name, entry, "{value, unit}")
                raw, unit = entry["value"], str(entry["unit"])
                if embedded:
                    raw = self._same_unit(name, embedded, unit, group)
        else:
            unit = ctx["dimension_units"].get(name)
            embedded = _split_number_unit(entry, group)                # QT11
            if embedded and unit:
                raw = self._same_unit(name, embedded, str(unit), group)
            elif embedded:
                raw, unit = embedded
            else:
                if not unit:
                    raise ValidationError(                                # QT13
                        _unreadable_dimension_message(name, entry, group), name,
                        entry, "{value, unit} or dimension_units mapping")
                raw = entry
        question = _which_number_question(name, raw, group, unit)      # QT14
        if question:
            raise ValidationError(question, name, raw, "finite decimal number")
        value = _decimal(raw, name, strictly_positive=True)
        converted = self._convert(value, unit, to_unit, group)
        record = {"field": name, "input_value": str(raw), "input_unit": unit,
                  "output_value": _plain(converted), "output_unit": to_unit,
                  "conversion_group": group,
                  "source_id": PACK["unit_conversions_source_id"]}
        pack_unit = _canonical_unit(unit, group)
        if pack_unit != unit:                                     # QT10
            record["pack_unit"] = pack_unit
        if record not in ctx["conversions"]:
            ctx["conversions"].append(record)
        return converted

    @staticmethod
    def _same_unit(name: str, embedded: tuple[str, str], unit: str, group: str) -> str:
        """QT11: a unit written in the value and a unit given beside it must
        name the same pack unit; the number is then read under ``unit``."""
        if _canonical_unit(embedded[1], group) != _canonical_unit(unit, group):
            raise ValidationError(
                f"dimension '{name}' gives two different units ({embedded[1]!r} in the "
                f"value and {unit!r} beside it); send one", name,
                f"{embedded[0]} {embedded[1]}", "one unit")
        return embedded[0]

    @staticmethod
    def _count(ctx: dict, name: str, *, default: Optional[str] = None,
               allow_zero: bool = False, integer: bool = True) -> Decimal:
        entry = ctx["dimensions"].get(name)
        if entry in (None, ""):
            if default is None:
                raise IndeterminateError(f"missing required dimension: {name}", name, None)
            value = Decimal(default)
        else:
            if isinstance(entry, dict):
                supplied_unit = entry.get("unit")
                if supplied_unit is not None and not _is_count_unit(supplied_unit, name):
                    raise ValidationError(f"'{name}' is unitless: send a whole number such as "
                                          f"{{\"{name}\": 2}} or {{\"value\": 2, \"unit\": \"count\"}}",
                                          name, entry,
                                          "unitless count")
                raw = entry.get("value")
            else:
                raw = entry
            value = _decimal(raw, name, minimum=Decimal("0") if allow_zero else None,
                             strictly_positive=not allow_zero)
        if integer and value != value.to_integral_value():
            raise ValidationError(f"'{name}' must be an integer", name, str(value),
                                  "whole number")
        return value

    @staticmethod
    def _text(ctx: dict, name: str) -> str:
        value = ctx["dimensions"].get(name)
        if value in (None, ""):
            raise IndeterminateError(f"missing required dimension: {name}", name, None)
        if isinstance(value, dict):
            value = value.get("value")
        if value in (None, ""):
            raise IndeterminateError(f"missing required dimension: {name}", name, None)
        return str(value)

    def _area(self, ctx: dict) -> tuple[Decimal, dict]:
        if ctx["dimensions"].get("area") not in (None, ""):
            area = self._dim(ctx, "area", "ft2", "area_ft2")
            return area, {"area_ft2": _plain(area), "area_basis": "supplied_area"}
        for left, right in (("length", "height"), ("width", "height"),
                            ("length", "width")):
            if (ctx["dimensions"].get(left) not in (None, "") and
                    ctx["dimensions"].get(right) not in (None, "")):
                a = self._dim(ctx, left, "ft", "length_ft")
                b = self._dim(ctx, right, "ft", "length_ft")
                return a * b, {"area_ft2": _plain(a * b),
                               "area_basis": f"{left}_ft * {right}_ft"}
        raise IndeterminateError("missing required dimension: area OR two planar dimensions",
                                 "area", None)

    @staticmethod
    def _waste(item: dict, material: str) -> dict:
        bundled = PACK["waste_factors"][material]
        override = item.get("waste_override")
        if override is None:
            percent = _decimal(bundled["percent"], "waste.percent",
                               minimum=Decimal("0"))
            return {"percent": _plain(percent),
                    "multiplier": _plain(Decimal("1") + percent / Decimal(
                        PACK["constants"]["percent_denominator"]["value"])),
                    "basis": "material_pack_default", "overridden": False,
                    "source_id": bundled["source_id"], "note": bundled.get("note")}
        reason = None
        if isinstance(override, dict):
            raw = override.get("percent")
            reason = override.get("reason")
        else:
            raw = override
        percent = _decimal(raw, "waste_override.percent", minimum=Decimal("0"))
        if percent > Decimal(PACK["constants"]["percent_denominator"]["value"]):
            raise ValidationError("waste override must be <= 100 percent",
                                  "waste_override.percent", str(percent), "0..100")
        return {"percent": _plain(percent),
                "multiplier": _plain(Decimal("1") + percent / Decimal(
                    PACK["constants"]["percent_denominator"]["value"])),
                "basis": "caller_override", "overridden": True,
                "source_id": "caller_supplied", "reason": reason,
                "replaces_default": deepcopy(bundled)}

    def _line(self, *, item: dict, item_id: str, assembly: str, trade: str,
              material: str, unit: str, net: Decimal, formula: str,
              operands: dict, source_ids: set[str], ctx: dict,
              weight: Optional[dict] = None, suffix: Optional[str] = None) -> dict:
        waste = self._waste(item, material)
        exact_raw = net * Decimal(waste["multiplier"])
        rounding = PACK["purchase_increments"][material]
        increment = Decimal(rounding["quantity"])
        purchase = ((exact_raw / increment).to_integral_value(
            rounding=ROUND_CEILING) * increment)
        all_sources = set(source_ids)
        all_sources.update(conversion["source_id"]
                           for conversion in ctx["conversions"])
        all_sources.add(PACK["constants"]["percent_denominator"]["source_id"])
        all_sources.add(rounding["source_id"])
        if waste["source_id"] != "caller_supplied":
            all_sources.add(waste["source_id"])
        line_id = f"{item_id}:{suffix or material}"
        output = {
            "id": line_id, "item_id": item_id, "status": "determinate",
            "assembly": assembly, "trade": trade, "material": material,
            "net_qty": _qty(net), "exact_qty": _qty(exact_raw),
            "purchase_qty": _increment_qty(purchase, rounding["quantity"]),
            "unit": unit,
            "quantity_semantics": {
                "net_qty": "geometry before waste",
                "exact_qty": "waste-adjusted calculation quantity at 0.001 output precision",
                "purchase_qty": "waste-adjusted quantity rounded up to purchase increment",
            },
            "waste": waste,
            "purchase_rounding": {
                "mode": "ROUND_CEILING", "increment": rounding["quantity"],
                "unit": rounding["unit"], "source_id": rounding["source_id"],
                "note": rounding.get("note"),
            },
            "formula": formula, "operands": operands,
            "geometry": {"unit_system": ctx["unit_system"],
                         **({"unit_system_basis": ctx["unit_system_basis"]}
                            if ctx.get("unit_system_basis") else {}),
                         **({"dimension_names_read": dict(ctx["dimension_names_read"])}
                            if ctx.get("dimension_names_read") else {}),
                         **({"assembly_read": dict(ctx["assembly_read"])}
                            if ctx.get("assembly_read") else {}),
                         "measurement_source": ctx["measurement_source"],
                         "conversions": deepcopy(ctx["conversions"])},
            "source_ids": sorted(all_sources),
            "material_pack_version": PACK["pack_version"],
        }
        if weight is not None:
            output["weight"] = weight
        return output

    def _concrete(self, item: dict, ctx: dict, assembly: str, item_id: str) -> list[dict]:
        if assembly == "concrete_slab":
            a = self._dim(ctx, "length", "ft", "length_ft")
            b = self._dim(ctx, "width", "ft", "length_ft")
            c = self._dim(ctx, "thickness", "ft", "length_ft")
            names = ("length_ft", "width_ft", "thickness_ft")
        elif assembly == "concrete_footing":
            a = self._dim(ctx, "length", "ft", "length_ft")
            b = self._dim(ctx, "width", "ft", "length_ft")
            c = self._dim(ctx, "depth", "ft", "length_ft")
            names = ("length_ft", "width_ft", "depth_ft")
        elif assembly == "concrete_wall":
            a = self._dim(ctx, "length", "ft", "length_ft")
            b = self._dim(ctx, "height", "ft", "length_ft")
            c = self._dim(ctx, "thickness", "ft", "length_ft")
            names = ("length_ft", "height_ft", "thickness_ft")
        else:
            height = self._dim(ctx, "height", "ft", "length_ft")
            column_sources = set(PACK["assemblies"][assembly]["source_ids"])
            if ctx["dimensions"].get("diameter") not in (None, ""):
                diameter = self._dim(ctx, "diameter", "ft", "length_ft")
                pi_pin = Decimal(PACK["constants"]["pi_pin"]["value"])
                circle_divisor = Decimal(
                    PACK["constants"]["circular_area_divisor"]["value"])
                volume_ft3 = pi_pin * diameter * diameter / circle_divisor * height
                operands = {"shape": "circular", "diameter_ft": _plain(diameter),
                            "height_ft": _plain(height), "pi_pin": _plain(pi_pin),
                            "circular_area_divisor": _plain(circle_divisor),
                            "net_ft3": _plain(volume_ft3)}
                column_sources.update({PACK["constants"]["pi_pin"]["source_id"],
                                       PACK["constants"]["circular_area_divisor"]["source_id"]})
            else:
                width = self._dim(ctx, "width", "ft", "length_ft")
                depth = self._dim(ctx, "depth", "ft", "length_ft")
                volume_ft3 = width * depth * height
                operands = {"shape": "rectangular", "width_ft": _plain(width),
                            "depth_ft": _plain(depth), "height_ft": _plain(height),
                            "net_ft3": _plain(volume_ft3)}
            ft3_per_yd3 = Decimal(PACK["unit_conversions"]["volume_ft3"]["yd3"])
            net = volume_ft3 / ft3_per_yd3
            operands.update({"ft3_per_yd3": _plain(ft3_per_yd3),
                             "net_yd3": _plain(net)})
            definition = PACK["assemblies"][assembly]
            density = Decimal(PACK["constants"]["concrete_density_lb_per_yd3"]["value"])
            column_sources.update({
                PACK["constants"]["concrete_density_lb_per_yd3"]["source_id"],
                PACK["unit_conversions_source_id"]})
            return [self._line(
                item=item, item_id=item_id, assembly=assembly, trade="concrete",
                material="ready_mix_concrete", unit="yd3", net=net,
                formula=definition["formula"], operands=operands,
                source_ids=column_sources, ctx=ctx,
                weight={"net_lb": _qty(net * density),
                        "density_lb_per_yd3": _plain(density)})]
        volume_ft3 = a * b * c
        ft3_per_yd3 = Decimal(PACK["unit_conversions"]["volume_ft3"]["yd3"])
        net = volume_ft3 / ft3_per_yd3
        operands = {names[0]: _plain(a), names[1]: _plain(b), names[2]: _plain(c),
                    "net_ft3": _plain(volume_ft3),
                    "ft3_per_yd3": _plain(ft3_per_yd3), "net_yd3": _plain(net)}
        definition = PACK["assemblies"][assembly]
        density = Decimal(PACK["constants"]["concrete_density_lb_per_yd3"]["value"])
        return [self._line(
            item=item, item_id=item_id, assembly=assembly, trade="concrete",
            material="ready_mix_concrete", unit="yd3", net=net,
            formula=definition["formula"], operands=operands,
            source_ids=set(definition["source_ids"]) | {
                PACK["constants"]["concrete_density_lb_per_yd3"]["source_id"],
                PACK["unit_conversions_source_id"]}, ctx=ctx,
            weight={"net_lb": _qty(net * density),
                    "density_lb_per_yd3": _plain(density)})]

    def _rebar(self, item: dict, ctx: dict, item_id: str) -> list[dict]:
        length = self._dim(ctx, "length", "ft", "length_ft")
        width = self._dim(ctx, "width", "ft", "length_ft")
        spacing = self._dim(ctx, "spacing", "ft", "length_ft")
        layers = self._count(ctx, "layers", default=PACK["constants"]["default_layers"]["value"])
        size = self._text(ctx, "bar_size")
        weight_factor = PACK["rebar_unit_weights_lb_per_ft"].get(size)
        if not weight_factor:
            raise IndeterminateError(f"rebar material not in pack {PACK['pack_version']}: {size}",
                                     "bar_size", size)
        endpoint = Decimal(PACK["constants"]["bar_grid_endpoint_addition"]["value"])
        across_width = ((width / spacing).to_integral_value(rounding=ROUND_CEILING)
                        + endpoint)
        across_length = ((length / spacing).to_integral_value(rounding=ROUND_CEILING)
                         + endpoint)
        net_lf = (across_width * length + across_length * width) * layers
        lb_per_ft = Decimal(weight_factor["value"])
        definition = PACK["assemblies"]["rebar_grid"]
        operands = {"length_ft": _plain(length), "width_ft": _plain(width),
                    "spacing_ft": _plain(spacing), "layers": _plain(layers),
                    "bars_parallel_length": _plain(across_width),
                    "bars_parallel_width": _plain(across_length),
                    "bar_size": size, "lb_per_ft": weight_factor["value"],
                    "bar_grid_endpoint_addition": _plain(endpoint),
                    "net_lf": _plain(net_lf)}
        line = self._line(
            item=item, item_id=item_id, assembly="rebar_grid", trade="reinforcing_steel",
            material="reinforcing_bar", unit="lf", net=net_lf,
            formula=definition["formula"], operands=operands,
            source_ids=set(definition["source_ids"]) | {weight_factor["source_id"],
                PACK["constants"]["bar_grid_endpoint_addition"]["source_id"]},
            ctx=ctx, weight={"bar_size": size, "lb_per_ft": weight_factor["value"],
                             "net_lb": _qty(net_lf * lb_per_ft)})
        line["weight"].update({
            "exact_lb": _qty(Decimal(line["exact_qty"]) * lb_per_ft),
            "purchase_lb": _qty(Decimal(line["purchase_qty"]) * lb_per_ft),
        })
        return [line]

    def _wood_wall(self, item: dict, ctx: dict, item_id: str) -> list[dict]:
        length = self._dim(ctx, "length", "ft", "length_ft")
        height = self._dim(ctx, "height", "ft", "length_ft")
        spacing = self._dim(ctx, "stud_spacing", "ft", "length_ft")
        corners = self._count(ctx, "corners", default="0", allow_zero=True)
        openings = self._count(ctx, "openings", default="0", allow_zero=True)
        corner_extra = Decimal(PACK["constants"]["corner_extra_studs"]["value"])
        opening_extra = Decimal(PACK["constants"]["opening_extra_studs"]["value"])
        plate_runs = Decimal(PACK["constants"]["wall_plate_runs"]["value"])
        end_stud = Decimal(PACK["constants"]["wall_end_stud"]["value"])
        nominal_thickness = Decimal(PACK["constants"]["nominal_2x4_thickness_in"]["value"])
        nominal_width = Decimal(PACK["constants"]["nominal_2x4_width_in"]["value"])
        board_foot_divisor = Decimal(PACK["constants"]["board_foot_divisor"]["value"])
        studs = ((length / spacing).to_integral_value(rounding=ROUND_CEILING)
                 + end_stud + corners * corner_extra + openings * opening_extra)
        board_ft = (nominal_thickness * nominal_width
                    * (studs * height + plate_runs * length) / board_foot_divisor)
        definition = PACK["assemblies"]["wood_wall_framing"]
        sources = set(definition["source_ids"]) | {
            PACK["constants"]["corner_extra_studs"]["source_id"],
            PACK["constants"]["opening_extra_studs"]["source_id"],
            PACK["constants"]["wall_plate_runs"]["source_id"],
            PACK["constants"]["wall_end_stud"]["source_id"],
            PACK["constants"]["nominal_2x4_thickness_in"]["source_id"],
            PACK["constants"]["nominal_2x4_width_in"]["source_id"],
            PACK["constants"]["board_foot_divisor"]["source_id"]}
        common = {"length_ft": _plain(length), "height_ft": _plain(height),
                  "stud_spacing_ft": _plain(spacing), "corners": _plain(corners),
                  "openings": _plain(openings), "corner_extra_studs": _plain(corner_extra),
                  "opening_extra_studs": _plain(opening_extra),
                  "wall_plate_runs": _plain(plate_runs), "net_studs": _plain(studs),
                  "wall_end_stud": _plain(end_stud),
                  "nominal_thickness_in": _plain(nominal_thickness),
                  "nominal_width_in": _plain(nominal_width),
                  "board_foot_divisor": _plain(board_foot_divisor),
                  "net_board_ft": _plain(board_ft), "nominal_member": "2x4"}
        return [
            self._line(item=item, item_id=item_id, assembly="wood_wall_framing",
                       trade="framing", material="wood_studs", unit="stud", net=studs,
                       formula=definition["formula"], operands=common,
                       source_ids=sources, ctx=ctx, suffix="studs"),
            self._line(item=item, item_id=item_id, assembly="wood_wall_framing",
                       trade="framing", material="dimensional_lumber", unit="board_ft",
                       net=board_ft, formula=definition["formula"], operands=common,
                       source_ids=sources, ctx=ctx, suffix="board-feet"),
        ]

    def _sheet_or_masonry(self, item: dict, ctx: dict, assembly: str,
                          item_id: str) -> list[dict]:
        area, area_operands = self._area(ctx)
        definitions = {
            "sheathing": ("wood_sheathing_4x8", "sheet",
                           PACK["constants"]["sheathing_sheet_area_ft2"],
                           lambda value, factor: value / factor),
            "drywall": ("drywall_4x8", "sheet",
                         PACK["constants"]["drywall_sheet_area_ft2"],
                         lambda value, factor: value / factor),
            "cmu_wall": ("cmu_8x8x16", "unit",
                         PACK["constants"]["cmu_units_per_ft2"],
                         lambda value, factor: value * factor),
            "brick_veneer": ("modular_brick", "brick",
                              PACK["constants"]["modular_brick_per_ft2"],
                              lambda value, factor: value * factor),
        }
        material, unit, constant, operation = definitions[assembly]
        factor = Decimal(constant["value"])
        net = operation(area, factor)
        definition = PACK["assemblies"][assembly]
        operands = {**area_operands, "factor": constant["value"],
                    "factor_source_id": constant["source_id"], "net": _plain(net)}
        return [self._line(
            item=item, item_id=item_id, assembly=assembly, trade=definition["trade"],
            material=material, unit=unit, net=net, formula=definition["formula"],
            operands=operands,
            source_ids=set(definition["source_ids"]) | {constant["source_id"]}, ctx=ctx)]

    def _dimensional_lumber(self, item: dict, ctx: dict, item_id: str) -> list[dict]:
        width = self._dim(ctx, "nominal_width", "in", "length_ft")
        thickness = self._dim(ctx, "nominal_thickness", "in", "length_ft")
        length = self._dim(ctx, "length", "ft", "length_ft")
        pieces = self._count(ctx, "pieces", default=PACK["constants"]["default_pieces"]["value"])
        board_foot_divisor = Decimal(PACK["constants"]["board_foot_divisor"]["value"])
        net = width * thickness * length * pieces / board_foot_divisor
        definition = PACK["assemblies"]["dimensional_lumber"]
        operands = {"nominal_width_in": _plain(width),
                    "nominal_thickness_in": _plain(thickness),
                    "length_ft": _plain(length), "pieces": _plain(pieces),
                    "board_foot_divisor": _plain(board_foot_divisor),
                    "net_board_ft": _plain(net)}
        return [self._line(
            item=item, item_id=item_id, assembly="dimensional_lumber", trade="framing",
            material="dimensional_lumber", unit="board_ft", net=net,
            formula=definition["formula"], operands=operands,
            source_ids=set(definition["source_ids"]) | {
                PACK["constants"]["board_foot_divisor"]["source_id"]}, ctx=ctx)]

    def _roofing(self, item: dict, ctx: dict, item_id: str) -> list[dict]:
        area, area_operands = self._area(ctx)
        pitch_sent = self._text(ctx, "pitch")
        pitch = _pitch_key(pitch_sent)                                  # QT11
        pitch_factor = PACK["roof_pitch_multipliers"].get(pitch)
        if not pitch_factor:
            raise IndeterminateError(
                f"roof pitch factor not in pack {PACK['pack_version']}: {pitch_sent}; "
                "give rise per 12 of run as one of "
                + ", ".join(PACK["roof_pitch_multipliers"])
                + " (\"6/12\" and \"6 in 12\" are read as \"6:12\")",
                "pitch", pitch_sent)
        square_area = PACK["constants"]["roofing_square_area_ft2"]
        net = area / Decimal(square_area["value"]) * Decimal(pitch_factor["value"])
        definition = PACK["assemblies"]["asphalt_shingle"]
        operands = {**area_operands, "square_area_ft2": square_area["value"],
                    "pitch": pitch, "pitch_multiplier": pitch_factor["value"],
                    **({"pitch_as_sent": pitch_sent} if pitch_sent != pitch else {}),
                    "net_squares": _plain(net)}
        return [self._line(
            item=item, item_id=item_id, assembly="asphalt_shingle", trade="roofing",
            material="asphalt_shingles", unit="square", net=net,
            formula=definition["formula"], operands=operands,
            source_ids=set(definition["source_ids"]) | {
                square_area["source_id"], pitch_factor["source_id"]}, ctx=ctx)]

    def _steel(self, item: dict, ctx: dict, item_id: str) -> list[dict]:
        shape = self._text(ctx, "shape")
        shape_factor = PACK["steel_shapes_lb_per_ft"].get(shape)
        if not shape_factor:
            raise IndeterminateError(f"steel shape not in pack {PACK['pack_version']}: {shape}",
                                     "shape", shape)
        length = self._dim(ctx, "length", "ft", "length_ft")
        pieces = self._count(ctx, "pieces", default=PACK["constants"]["default_pieces"]["value"])
        net_lb = Decimal(shape_factor["value"]) * length * pieces
        lb_per_short_ton = Decimal(PACK["unit_conversions"]["mass_lb"]["short_ton"])
        net_ton = net_lb / lb_per_short_ton
        definition = PACK["assemblies"]["structural_steel"]
        operands = {"shape": shape, "shape_lb_per_ft": shape_factor["value"],
                    "length_ft": _plain(length), "pieces": _plain(pieces),
                    "lb_per_short_ton": _plain(lb_per_short_ton),
                    "net_lb": _plain(net_lb), "net_short_ton": _plain(net_ton)}
        line = self._line(
            item=item, item_id=item_id, assembly="structural_steel",
            trade="structural_steel", material="structural_steel", unit="short_ton",
            net=net_ton, formula=definition["formula"], operands=operands,
            source_ids=set(definition["source_ids"]) | {shape_factor["source_id"],
                PACK["unit_conversions_source_id"]},
            ctx=ctx, weight={"shape": shape, "lb_per_ft": shape_factor["value"],
                             "net_lb": _qty(net_lb), "net_short_ton": _qty(net_ton)})
        line["weight"].update({
            "exact_lb": _qty(Decimal(line["exact_qty"]) * lb_per_short_ton),
            "purchase_lb": _qty(Decimal(line["purchase_qty"]) * lb_per_short_ton),
        })
        return [line]

    def _sitework(self, item: dict, ctx: dict, assembly: str,
                  item_id: str) -> list[dict]:
        length = self._dim(ctx, "length", "ft", "length_ft")
        width = self._dim(ctx, "width", "ft", "length_ft")
        depth = self._dim(ctx, "depth", "ft", "length_ft")
        volume_ft3 = length * width * depth
        ft3_per_yd3 = Decimal(PACK["unit_conversions"]["volume_ft3"]["yd3"])
        volume_yd3 = volume_ft3 / ft3_per_yd3
        definition = PACK["assemblies"][assembly]
        operands = {"length_ft": _plain(length), "width_ft": _plain(width),
                    "depth_ft": _plain(depth), "net_ft3": _plain(volume_ft3),
                    "ft3_per_yd3": _plain(ft3_per_yd3),
                    "net_yd3": _plain(volume_yd3)}
        if assembly == "excavation":
            return [self._line(
                item=item, item_id=item_id, assembly=assembly, trade="sitework",
                material="excavated_earth", unit="yd3", net=volume_yd3,
                formula=definition["formula"], operands=operands,
                source_ids=set(definition["source_ids"]) | {
                    PACK["unit_conversions_source_id"]}, ctx=ctx)]
        density = PACK["constants"]["aggregate_density_short_ton_per_yd3"]
        net_ton = volume_yd3 * Decimal(density["value"])
        operands.update({"density_short_ton_per_yd3": density["value"],
                         "density_source_id": density["source_id"],
                         "net_short_ton": _plain(net_ton)})
        return [self._line(
            item=item, item_id=item_id, assembly=assembly, trade="sitework",
            material="aggregate_base", unit="short_ton", net=net_ton,
            formula=definition["formula"], operands=operands,
            source_ids=set(definition["source_ids"]) | {density["source_id"],
                PACK["unit_conversions_source_id"]}, ctx=ctx)]

    def _paint(self, item: dict, ctx: dict, item_id: str) -> list[dict]:
        area, area_operands = self._area(ctx)
        coats = self._count(ctx, "coats")
        coverage = PACK["constants"]["paint_coverage_ft2_per_gallon"]
        net = area / Decimal(coverage["value"]) * coats
        definition = PACK["assemblies"]["paint"]
        operands = {**area_operands, "coats": _plain(coats),
                    "coverage_ft2_per_gallon": coverage["value"],
                    "coverage_source_id": coverage["source_id"],
                    "net_gallons": _plain(net)}
        return [self._line(
            item=item, item_id=item_id, assembly="paint", trade="finishes",
            material="paint", unit="gallon", net=net,
            formula=definition["formula"], operands=operands,
            source_ids=set(definition["source_ids"]) | {coverage["source_id"]}, ctx=ctx)]

    def _finish_line(self, item: dict, ctx: dict, item_id: str, assembly: str,
                     material: str, unit: str, net: Decimal, operands: dict,
                     suffix: Optional[str] = None) -> dict:
        definition = PACK["assemblies"][assembly]
        sources = set(definition["source_ids"])
        if "room_perimeter_multiplier" in operands:
            sources.add(PACK["constants"]["room_perimeter_multiplier"]["source_id"])
        return self._line(
            item=item, item_id=item_id, assembly=assembly, trade=definition["trade"],
            material=material, unit=unit, net=net, formula=definition["formula"],
            operands=operands, source_ids=sources, ctx=ctx, suffix=suffix)

    @staticmethod
    def _given(ctx: dict, name: str) -> bool:
        return ctx["dimensions"].get(name) not in (None, "")

    def _less_openings(self, ctx: dict, run: Decimal, operands: dict) -> Decimal:
        """QT15: take door or appliance openings off a run, never below zero."""
        if not self._given(ctx, "opening_width"):
            return run
        opening = self._dim(ctx, "opening_width", "ft", "length_ft")
        if opening >= run:
            raise ValidationError("'opening_width' must be less than the run it is taken from",
                                  "opening_width", _plain(opening), f"< {_plain(run)} ft")
        operands["opening_width_ft"] = _plain(opening)
        return run - opening

    def _tile(self, item: dict, ctx: dict, item_id: str) -> list[dict]:
        area, operands = self._area(ctx)
        length = self._dim(ctx, "tile_length", "ft", "length_ft")
        width = self._dim(ctx, "tile_width", "ft", "length_ft")
        net = area / (length * width)
        operands = {**operands, "tile_length_ft": _plain(length),
                    "tile_width_ft": _plain(width),
                    "tile_area_ft2": _plain(length * width),
                    "joints": "ignored", "net_tiles": _plain(net)}
        return [self._finish_line(item, ctx, item_id, "tile", "tile", "tile", net, operands)]

    def _flooring(self, item: dict, ctx: dict, item_id: str) -> list[dict]:
        area, operands = self._area(ctx)
        lines = [self._finish_line(item, ctx, item_id, "flooring", "flooring", "ft2",
                                   area, dict(operands), "area")]
        if self._given(ctx, "box_coverage"):
            coverage = self._dim(ctx, "box_coverage", "ft2", "area_ft2")
            net = area / coverage
            lines.append(self._finish_line(
                item, ctx, item_id, "flooring", "flooring_boxes", "box", net,
                {**operands, "box_coverage_ft2": _plain(coverage),
                 "net_boxes": _plain(net)}, "boxes"))
        return lines

    def _trim(self, item: dict, ctx: dict, item_id: str) -> list[dict]:
        room = [self._given(ctx, name) for name in ("room_length", "room_width")]
        if self._given(ctx, "length") and any(room):
            raise ValidationError("send either 'length' or the room's two sides, not both",
                                  "length", ctx["dimensions"]["length"],
                                  "length OR room_length and room_width")
        if any(room):
            a = self._dim(ctx, "room_length", "ft", "length_ft")
            b = self._dim(ctx, "room_width", "ft", "length_ft")
            multiplier = Decimal(PACK["constants"]["room_perimeter_multiplier"]["value"])
            run = multiplier * (a + b)
            operands = {"room_length_ft": _plain(a), "room_width_ft": _plain(b),
                        "room_perimeter_multiplier": _plain(multiplier),
                        "length_ft": _plain(run), "length_basis": "room_perimeter"}
        else:
            run = self._dim(ctx, "length", "ft", "length_ft")
            operands = {"length_ft": _plain(run), "length_basis": "supplied_length"}
        net = self._less_openings(ctx, run, operands)
        operands["net_lf"] = _plain(net)
        lines = [self._finish_line(item, ctx, item_id, "trim", "trim", "lf", net,
                                   dict(operands), "length")]
        if self._given(ctx, "stock_length"):
            stock = self._dim(ctx, "stock_length", "ft", "length_ft")
            pieces = net / stock
            lines.append(self._finish_line(
                item, ctx, item_id, "trim", "trim_pieces", "piece", pieces,
                {**operands, "stock_length_ft": _plain(stock),
                 "net_pieces": _plain(pieces)}, "pieces"))
        return lines

    def _cabinets(self, item: dict, ctx: dict, item_id: str) -> list[dict]:
        run = self._dim(ctx, "length", "ft", "length_ft")
        operands = {"length_ft": _plain(run)}
        net = self._less_openings(ctx, run, operands)
        operands["net_lf"] = _plain(net)
        return [self._finish_line(item, ctx, item_id, "cabinets", "cabinets", "lf",
                                  net, operands)]

    def _calculate_item(self, item: dict, options: dict, index: int) -> list[dict]:
        assembly = str(item.get("assembly", ""))
        if not assembly:
            raise IndeterminateError("missing required field: assembly", "assembly", None)
        read_as, near = _read_assembly_name(item.get("assembly"))      # QT18
        if read_as is None:
            raise IndeterminateError(_unknown_assembly_reason(assembly, near),
                                     "assembly", assembly)
        sent_assembly = assembly
        if read_as != assembly:
            item = {**item, "assembly": read_as}
            assembly = read_as
        ctx = self._geometry_context(item, options)
        if sent_assembly != assembly:
            ctx["assembly_read"] = {"sent": sent_assembly, "read_as": assembly}
        item_id = str(item.get("id") or f"item-{index + 1:04d}")
        if assembly.startswith("concrete_"):
            return self._concrete(item, ctx, assembly, item_id)
        if assembly == "rebar_grid":
            return self._rebar(item, ctx, item_id)
        if assembly == "wood_wall_framing":
            return self._wood_wall(item, ctx, item_id)
        if assembly in {"sheathing", "drywall", "cmu_wall", "brick_veneer"}:
            return self._sheet_or_masonry(item, ctx, assembly, item_id)
        if assembly == "dimensional_lumber":
            return self._dimensional_lumber(item, ctx, item_id)
        if assembly == "asphalt_shingle":
            return self._roofing(item, ctx, item_id)
        if assembly == "structural_steel":
            return self._steel(item, ctx, item_id)
        if assembly in {"excavation", "aggregate_base"}:
            return self._sitework(item, ctx, assembly, item_id)
        if assembly == "paint":
            return self._paint(item, ctx, item_id)
        if assembly == "tile":
            return self._tile(item, ctx, item_id)
        if assembly == "flooring":
            return self._flooring(item, ctx, item_id)
        if assembly == "trim":
            return self._trim(item, ctx, item_id)
        if assembly == "cabinets":
            return self._cabinets(item, ctx, item_id)
        raise IndeterminateError(f"assembly not implemented in pack {PACK['pack_version']}: {assembly}",
                                 "assembly", assembly)

    @staticmethod
    def _add_totals(target: dict, line: dict) -> None:
        unit = line["unit"]
        bucket = target.setdefault(unit, {"net_qty": Decimal("0"),
                                          "exact_qty": Decimal("0"),
                                          "purchase_qty": Decimal("0")})
        for key in bucket:
            bucket[key] += Decimal(line[key])

    @staticmethod
    def _format_totals(target: dict) -> dict:
        return {unit: {key: _qty(value) for key, value in values.items()}
                for unit, values in sorted(target.items())}

    def _build_rollups(self, lines: list[dict]) -> tuple[list[dict], dict, dict]:
        assemblies: dict[str, dict] = {}
        trades: dict[str, dict] = {}
        grand: dict = {}
        for line in lines:
            assembly = assemblies.setdefault(line["item_id"], {
                "item_id": line["item_id"], "assembly": line["assembly"],
                "trade": line["trade"], "raw": {}})
            self._add_totals(assembly["raw"], line)
            self._add_totals(trades.setdefault(line["trade"], {}), line)
            self._add_totals(grand, line)
        assembly_rollups = [
            {"item_id": value["item_id"], "assembly": value["assembly"],
             "trade": value["trade"],
             "totals_by_unit": self._format_totals(value["raw"])}
            for value in assemblies.values()
        ]
        trade_rollups = {trade: {"totals_by_unit": self._format_totals(values)}
                         for trade, values in sorted(trades.items())}
        return assembly_rollups, trade_rollups, self._format_totals(grand)

    def calculate_takeoff(self, items: list, options: dict) -> dict:
        if not items:
            raise ValidationError("'items' must contain at least one item", "items", items,
                                  "non-empty array")
        requested_pack = options.get("material_pack_version")
        if requested_pack and requested_pack != PACK["pack_version"]:
            raise ValidationError("requested material pack is not bundled",
                                  "options.material_pack_version", requested_pack,
                                  PACK["pack_version"])
        inputs = {"items": deepcopy(items), "options": deepcopy(options)}
        lines = []
        indeterminate = []
        seen_ids = set()
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                raise ValidationError("each takeoff item must be an object",
                                      f"items[{index}]", item, "object")
            item_id = str(item.get("id") or f"item-{index + 1:04d}")
            if item_id in seen_ids:
                raise ValidationError("item ids must be unique", "id", item_id, "unique")
            seen_ids.add(item_id)
            try:
                lines.extend(self._calculate_item(item, options, index))
            except IndeterminateError as exc:
                indeterminate.append({
                    "id": item_id, "assembly": item.get("assembly"),
                    "status": "indeterminate", "reason": str(exc),
                    "field": exc.field, "value": exc.value,
                    "excluded_from_totals": True,
                    "material_pack_version": PACK["pack_version"],
                })
        assembly_rollups, trade_rollups, grand_units = self._build_rollups(lines)
        if lines and not indeterminate:
            status = "complete_for_supplied_items"
        elif lines:
            status = "partial_indeterminate"
        else:
            status = "indeterminate"
        source_ids = sorted({source_id for line in lines
                             for source_id in line["source_ids"]
                             if source_id in _SOURCES})
        input_sha = _digest(inputs)
        result = {
            "takeoff_status": status,
            "project_id": options.get("project_id"),
            "revision_id": options.get("revision_id"),
            "inputs": inputs,
            "input_sha256": input_sha,
            "line_items": lines,
            "indeterminate": indeterminate,
            "assembly_rollups": assembly_rollups,
            "trade_rollups": trade_rollups,
            "grand_rollup": {
                "totals_by_unit": grand_units,
                "determinate_line_count": len(lines),
                "indeterminate_item_count": len(indeterminate),
                "coverage_complete_for_supplied_items": not indeterminate,
                "conservation_basis": "unit-resolved; unlike units are never summed",
            },
            "material_pack": {
                "version": PACK["pack_version"],
                "effective_as_of": PACK["effective_as_of"],
                "sha256": MATERIAL_PACK_SHA256,
                "sources_used": [deepcopy(_SOURCES[source_id])
                                 for source_id in source_ids],
            },
            "lineage": {
                "producer": {"agent_id": self.config.name,
                             "version": self.config.version},
                "input_sha256": input_sha,
                "material_pack": {"version": PACK["pack_version"],
                                  "sha256": MATERIAL_PACK_SHA256},
                "source_ids_used": source_ids,
                "upstream_measurements": sorted({
                    line["geometry"]["measurement_source"] for line in lines
                    if line["geometry"].get("measurement_source")}),
            },
            "downstream": {
                "cost_estimator_ready": bool(lines),
                "quantity_source": "line_items",
                "audit_binding": "audit_sha256",
            },
            "disclaimer": PACK["disclaimer"],
        }
        self.assert_conservation(result)
        result["audit_sha256"] = _digest(result)
        takeoff_id = "qt-" + result["audit_sha256"][:24]
        result["notary_payload"] = self._notary_payload(result["audit_sha256"], takeoff_id)
        return result

    @staticmethod
    def _notary_payload(audit_sha256: str, takeoff_id: str) -> dict:
        return {"content_digest": audit_sha256,
                "context": f"quantity-takeoff:takeoff:{takeoff_id}",
                "digest_algorithm": "sha256"}

    def assert_conservation(self, result: dict) -> None:
        lines = [line for line in result.get("line_items", [])
                 if line.get("status") == "determinate"]
        expected_assemblies, expected_trades, expected_grand = self._build_rollups(lines)
        if result.get("assembly_rollups") != expected_assemblies:
            raise AssertionError("QT9 conservation drift: assembly rollups")
        if result.get("trade_rollups") != expected_trades:
            raise AssertionError("QT9 conservation drift: trade rollups")
        grand = result.get("grand_rollup", {})
        if grand.get("totals_by_unit") != expected_grand:
            raise AssertionError("QT9 conservation drift: grand rollup")
        if grand.get("determinate_line_count") != len(lines):
            raise AssertionError("QT9 conservation drift: determinate line count")
        for line in lines:
            exact = Decimal(line["exact_qty"])
            purchase = Decimal(line["purchase_qty"])
            increment = Decimal(line["purchase_rounding"]["increment"])
            if purchase < exact:
                raise AssertionError(f"QT7 conservative rounding drift: {line['id']}")
            if purchase % increment != 0:
                raise AssertionError(f"QT7 purchase increment drift: {line['id']}")

    def verify_result(self, result: dict) -> dict:
        supplied = str(result.get("audit_sha256", ""))
        content = deepcopy(result)
        for field in _DERIVED_AUDIT_FIELDS:
            content.pop(field, None)
        computed = _digest(content)
        try:
            self.assert_conservation(result)
            conservation_valid = True
            conservation_error = None
        except (AssertionError, KeyError, InvalidOperation, TypeError) as exc:
            conservation_valid = False
            conservation_error = str(exc)
        expected_notary = self._notary_payload(supplied, "qt-" + supplied[:24])
        notary_valid = result.get("notary_payload") == expected_notary
        return {
            "valid": (bool(supplied) and supplied == computed
                      and conservation_valid and notary_valid),
            "audit_hash_valid": bool(supplied) and supplied == computed,
            "conservation_valid": conservation_valid,
            "conservation_error": conservation_error,
            "notary_payload_valid": notary_valid,
            "supplied_sha256": supplied,
            "computed_sha256": computed,
            "material_pack_current": (result.get("material_pack", {}).get("sha256")
                                      == MATERIAL_PACK_SHA256),
            "current_material_pack_sha256": MATERIAL_PACK_SHA256,
        }


def build(config: Optional[AgentConfig] = None) -> QuantityTakeoffCore:
    return QuantityTakeoffCore(config)
