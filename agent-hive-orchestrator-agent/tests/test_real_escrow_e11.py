"""The hive settles real escrows that require approval (escrow E11)."""
import asyncio
import copy
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_core as T  # noqa: E402

ESCROW_SRC = HERE.parents[1] / "agent-escrow-agent" / "src"


def _real_escrow():
    saved = {k: sys.modules.pop(k) for k in list(sys.modules)
             if k == "src" or k.startswith("src.")}
    try:
        spec = importlib.util.spec_from_file_location(
            "src", ESCROW_SRC / "__init__.py",
            submodule_search_locations=[str(ESCROW_SRC)])
        pkg = importlib.util.module_from_spec(spec)
        sys.modules["src"] = pkg
        spec.loader.exec_module(pkg)
        from src.core import build as build_escrow  # noqa: E402
        return build_escrow()
    finally:
        for k in [k for k in sys.modules if k == "src" or k.startswith("src.")]:
            sys.modules.pop(k)
        sys.modules.update(saved)


def _rails(escrow):
    rails = T.wired_rails()
    rails["escrow"] = escrow
    return rails


def _states(escrow):
    return [e.state for e in escrow._escrows.values()]


def test_accepted_work_releases_real_escrow():
    escrow = _real_escrow()
    res = T.solve(T.build(solvers=T.solvers(3), rails=_rails(escrow)))
    assert res["status"] == "ok"
    assert _states(escrow) and set(_states(escrow)) == {"RELEASED"}


def test_rejected_work_refunds_real_escrow():
    escrow = _real_escrow()
    T.solve(T.build(solvers=T.solvers(3, quality=0.2), rails=_rails(escrow)))
    assert _states(escrow) and set(_states(escrow)) == {"REFUNDED"}


def test_tokens_stay_out_of_job_lineage():
    escrow = _real_escrow()
    core = T.build(solvers=T.solvers(3), rails=_rails(escrow))
    res = T.solve(core)
    audit = T.run(core.process({"action": "audit_job",
                                "job_id": res["data"]["job_id"]}))
    blob = repr(res) + repr(audit)
    assert "rel_" not in blob and "ref_" not in blob
