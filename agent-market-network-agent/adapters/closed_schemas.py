"""Closed tool input schemas for the agent market network (NCS1-NCS4).

This server runs in its own container, outside the hosted gateway's
closed-schema pass, so it closes its own tools the same way.

NCS1 Declared == enforced: a tool publishes additionalProperties:false only
     when its argument model now rejects unknown fields (extra="forbid").
NCS2 Valid calls are unchanged: same fields, defaults and descriptions.
NCS3 Unknown fields are rejected with a validation error naming the field.
NCS4 Fail-safe: a tool that cannot be closed is left fully open (schema and
     model), so nothing claims what is not enforced. MARKET_CLOSED_SCHEMAS=0
     disables the pass.
"""
from __future__ import annotations

import os


def _tools(server):
    for obj in (server, getattr(server, "_mcp_server", None)):
        tm = getattr(obj, "_tool_manager", None)
        if isinstance(getattr(tm, "_tools", None), dict):
            return tm._tools
    return None


def _set(obj, attr, value):
    try:
        setattr(obj, attr, value)
    except Exception:
        object.__setattr__(obj, attr, value)


def _close_model(model):
    cfg = dict(getattr(model, "model_config", {}) or {})
    if cfg.get("extra") == "forbid":
        return model
    cfg["extra"] = "forbid"
    closed = type(model.__name__, (model,), {"model_config": cfg, "__module__": model.__module__})
    closed.model_rebuild(force=True)
    return closed


def apply(server) -> dict:
    report = {"closed": [], "skipped": {}}
    if os.environ.get("MARKET_CLOSED_SCHEMAS", "1") == "0":
        report["skipped"]["*"] = "disabled"
        return report
    tools = _tools(server)
    if tools is None:
        report["skipped"]["*"] = "no tool manager"
        return report
    for name, tool in tools.items():
        fm = getattr(tool, "fn_metadata", None)
        old_model = getattr(fm, "arg_model", None)
        old_params = getattr(tool, "parameters", None)
        try:
            closed = _close_model(old_model)
            params = dict(old_params or {})
            params["additionalProperties"] = False
            _set(fm, "arg_model", closed)
            _set(tool, "parameters", params)
            report["closed"].append(name)
        except Exception as e:                       # NCS4: restore both
            try:
                if old_model is not None:
                    _set(fm, "arg_model", old_model)
                _set(tool, "parameters", old_params)
            except Exception:
                pass
            report["skipped"][name] = f"{type(e).__name__}: {e}"[:200]
    return report
