"""
Put each tool's documented example into its input schema.

MOTIVATION (fleet spec check, 2026-12-11):
Listing sites and agent hosts (Glama, Smithery and others) build a sample
call for a tool from its JSON input schema. They fill in properties that
are required or carry an ``examples`` value. The entry tools keep their main
input out of ``required`` on purpose (so a call without it still reaches the
engine and gets ``first_call_help``), and none had a schema example. So the
generated sample for GHG Ledger's ``calculate_inventory`` was ``{}``, and 75
of the last 77 refused Ledger calls were exactly that empty call. The
working example existed, but only as text at the end of the description.

``attach_documented_examples(mcp)`` copies the "Example arguments: {...}"
JSON already written in a tool's description into its input schema: once as
a whole-call example at the schema root and once per top-level argument.
The description stays the single source, so the two cannot drift apart.

INVARIANTS (verified in test_schema_examples.py):
  X1. Only ``examples`` keys are added: to the schema root and to top-level
      properties named in the documented example. Tool names, descriptions,
      annotations, ``required``, types, defaults and every other schema key
      are unchanged, and argument validation is unchanged.
  X2. Every added value is taken verbatim from the description's
      "Example arguments" JSON; nothing is invented.
  X3. A property's own ``examples`` (if any) are kept; an argument whose
      documented value is empty or equal to its default gets none.
  X4. A tool with no documented example, or one that is not valid JSON,
      is left alone.
  X5. Idempotent: a second call changes nothing and returns 0.
  X6. Without the ``mcp`` SDK (the stdlib smoke shim) it is a no-op that
      returns 0 and never raises.

Usage (once, after the last ``@mcp.tool``):
    from fleet_utils.schema_examples import attach_documented_examples
    attach_documented_examples(mcp)
"""

from __future__ import annotations

import inspect
import json
import re
from typing import Any, Dict, List

__all__ = ["documented_examples", "attach_documented_examples"]

_LEAD = re.compile(r"Example arguments?\s*:\s*")


def documented_examples(description: str) -> List[Dict[str, Any]]:
    """Every JSON object that follows "Example arguments:" in a description."""
    found: List[Dict[str, Any]] = []
    for match in _LEAD.finditer(description or ""):
        text = description[match.end():]
        if not text.startswith("{"):
            continue
        try:
            value, _ = json.JSONDecoder().raw_decode(text)
        except ValueError:                                               # X4
            continue
        if isinstance(value, dict):
            found.append(value)
    return found


def _is_empty(value: Any) -> bool:
    return value is None or value == {} or value == [] or value == ""


def attach_documented_examples(server: Any) -> int:
    """Add schema examples to every documented tool; return how many changed."""
    try:
        import mcp.types  # noqa: F401
    except ImportError:                                                  # X6
        return 0
    manager = getattr(server, "_tool_manager", None)
    if manager is None or not hasattr(manager, "list_tools"):
        return 0
    tools = manager.list_tools()
    if inspect.isawaitable(tools):  # another FastMCP flavour: leave it alone
        getattr(tools, "close", lambda: None)()
        return 0
    changed = 0
    for tool in tools:
        schema = getattr(tool, "parameters", None)
        if not isinstance(schema, dict):
            continue
        examples = documented_examples(getattr(tool, "description", "") or "")
        if not examples:
            continue
        before = json.dumps(schema, sort_keys=True, default=str)
        if "examples" not in schema:
            schema["examples"] = [dict(example) for example in examples]
        props = schema.get("properties") or {}
        first = examples[0]
        for name, value in first.items():
            prop = props.get(name)
            if not isinstance(prop, dict) or "examples" in prop:         # X3
                continue
            if _is_empty(value) or ("default" in prop and prop["default"] == value):
                continue
            prop["examples"] = [value]                                   # X2
        if json.dumps(schema, sort_keys=True, default=str) != before:
            changed += 1
    return changed
