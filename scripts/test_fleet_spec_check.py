"""Tests for scripts/fleet_spec_check.py (SC1 to SC5), with no network."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fleet_spec_check as sc  # noqa: E402

EX = {"jurisdiction": "california", "sector": "energy"}
DESC = 'Scan rules. Example arguments: ' + json.dumps(EX)
SEAT_DESC = "Poll changes. It is not part of the free calls. Example arguments: {\"since\": 0}"


def fake(tools, instructions="x not part of the free calls", answer=None, sent=None):
    def transport(url, body, session=None, timeout=30):
        m = body["method"]
        if m == "initialize":
            return {"ok": True, "session": "s", "msg": {"result": {"instructions": instructions}}}
        if m == "notifications/initialized":
            return {"ok": True, "msg": {}}
        if m == "tools/list":
            return {"ok": True, "msg": {"result": {"tools": tools}}}
        if sent is not None:
            sent.append(body["params"])
        return {"ok": True, "ms": 5, "msg": {"result": answer or {
            "content": [{"type": "text", "text": json.dumps({"status": "success"})}]}}}
    return transport


def tool(name, desc=DESC, examples=True, props=("jurisdiction", "sector", "request_id",
                                                 "payment_ref")):
    schema = {"type": "object", "properties": {p: {} for p in props}}
    if examples:
        schema["examples"] = [sc.documented_example(desc)]
    return {"name": name, "description": desc, "inputSchema": schema}


def test_pass_and_sends_only_the_example(monkeypatch):                  # SC1, SC2
    sent = []
    rows = sc.check_server("regulatory-radar", ["scan_regulations"], True, True,
                           transport=fake([tool("scan_regulations"), tool("watch_changes", SEAT_DESC)],
                                          sent=sent))
    assert all(ok for _, _, ok, _ in rows), rows
    args = sent[0]["arguments"]
    assert "payment_ref" not in args
    assert args.pop("request_id").startswith("spec-check-")
    assert args == EX


def test_missing_schema_example_fails():                                 # SC1
    rows = sc.check_server("ghg-ledger", ["scan_regulations"], False, True,
                           transport=fake([tool("scan_regulations", examples=False)]))
    assert rows == [("ghg-ledger", "scan_regulations", False,
                     "example missing from inputSchema.examples")]
    rows = sc.check_server("ghg-ledger", ["scan_regulations"], False, False,
                           transport=fake([tool("scan_regulations", examples=False)]))
    assert rows[0][2]


def test_error_answers_fail():                                           # SC3
    for answer in (
            {"isError": True, "content": [{"type": "text", "text": json.dumps({"error_type": "ValidationError"})}]},
            {"content": [{"type": "text", "text": json.dumps({"status": "error", "message": "bad"})}]},
            {"content": [{"type": "text", "text": json.dumps({"result": json.dumps({"status": "failed"})})}]},
            {"content": [{"type": "text", "text": json.dumps({"error_type": "payment_required"})}]}):
        rows = sc.check_server("ghg-ledger", ["scan_regulations"], True, True,
                               transport=fake([tool("scan_regulations")], answer=answer))
        assert not rows[0][2], answer


def test_seat_only_wording():                                            # SC4
    rows = sc.check_server("regulatory-radar", [], True, True,
                           transport=fake([tool("watch_changes", "Poll. Example arguments: {}")]))
    assert not rows[0][2]
    rows = sc.check_server("regulatory-radar", [], True, True,
                           transport=fake([tool("watch_changes", SEAT_DESC)], instructions="free!"))
    assert not rows[0][2]


def test_exit_code(monkeypatch):                                         # SC5
    monkeypatch.setattr(sc, "check_server", lambda *a, **k: [("m", "t", True, "")])
    assert sc.main(["--no-calls"]) == 0
    monkeypatch.setattr(sc, "check_server", lambda *a, **k: [("m", "t", False, "x")])
    assert sc.main([]) == 1


def test_unreachable_server_fails():
    def down(url, body, session=None, timeout=30):
        return {"ok": False, "error": "URLError"}
    rows = sc.check_server("ghg-ledger", ["calculate_inventory"], True, True, transport=down)
    assert rows[0][2] is False and rows[0][3].startswith("initialize")


def test_each_run_is_one_fresh_probe_caller(monkeypatch):                # SC6
    import fleet_live_probe
    before = fleet_live_probe.UA
    seen = []

    def check(mount, *a, **k):
        seen.append(fleet_live_probe.UA)
        return [(mount, "t", True, "")]
    monkeypatch.setattr(sc, "check_server", check)
    assert sc.main([]) == 0
    assert sc.main([]) == 0
    assert fleet_live_probe.UA == before                   # restored after the run
    runs = sorted(set(seen))
    assert len(runs) == 2                                  # one identity per run
    for ua in runs:
        assert ua.startswith("viridis-fleet-probe/1.0 (+synthetic")
        assert "exclude from usage stats" in ua
    n = len(sc.CHECKS.keys() | sc.SEAT_ONLY.keys())
    assert seen[:n] == [seen[0]] * n                       # all servers share it


def test_ua_restored_when_a_check_raises(monkeypatch):                   # SC6
    import fleet_live_probe
    before = fleet_live_probe.UA

    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(sc, "check_server", boom)
    try:
        sc.main([])
    except RuntimeError:
        pass
    assert fleet_live_probe.UA == before


def test_payment_refusal_names_the_reason_and_still_fails():             # SC3, SC6
    body = {"error_type": "payment_required", "free_refusal": "pool"}
    for answer in ({"isError": True, "content": [{"type": "text", "text": json.dumps(body)}]},
                   {"content": [{"type": "text", "text": json.dumps(body)}]}):
        rows = sc.check_server("regulatory-radar", ["scan_regulations"], True, True,
                               transport=fake([tool("scan_regulations"),
                                               tool("watch_changes", SEAT_DESC)], answer=answer))
        call = [r for r in rows if r[1] == "scan_regulations"][0]
        assert call[2] is False
        assert "payment_required" in call[3] and "free_refusal: pool" in call[3]
