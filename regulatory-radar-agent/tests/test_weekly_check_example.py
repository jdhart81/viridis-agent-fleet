"""examples/weekly-check: WC1-WC4 against a local MCP endpoint that answers
with this agent's own monitor_changes tool."""
import asyncio
import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from adapters import mcp_server

SCRIPT = Path(__file__).resolve().parents[1] / "examples" / "weekly-check" / "radar_weekly_check.py"
spec = importlib.util.spec_from_file_location("radar_weekly_check", SCRIPT)
wc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wc)


class Fake:
    def __init__(self, mode="json", refuse=False, drop=None):
        self.mode, self.refuse, self.drop = mode, refuse, set(drop or ())
        self.requests = []

    def answer(self, body):
        if body.get("method") == "initialize":
            return {"jsonrpc": "2.0", "id": body["id"], "result": {
                "protocolVersion": wc.PROTOCOL, "capabilities": {},
                "serverInfo": {"name": "fake", "version": "0"}}}
        if body.get("method") == "tools/call":
            if self.refuse:
                return {"jsonrpc": "2.0", "id": body["id"],
                        "error": {"code": -32602, "message": "daily free limit reached"}}
            args = body["params"]["arguments"]
            text = asyncio.run(mcp_server.monitor_changes(args["jurisdiction"],
                                                          since_days=args["since_days"]))
            data = json.loads(text)
            data["changes"] = [c for c in data.get("changes", [])
                               if c.get("regulation_id") not in self.drop]
            return {"jsonrpc": "2.0", "id": body["id"], "result": {
                "content": [{"type": "text", "text": json.dumps(data)}], "isError": False}}
        return None


@pytest.fixture
def server():
    fake = Fake()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_a):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            fake.requests.append(({k.lower(): v for k, v in self.headers.items()}, body))
            reply = fake.answer(body)
            if reply is None:
                self.send_response(202)
                self.end_headers()
                return
            raw = json.dumps(reply)
            if fake.mode == "sse":
                raw = f"event: message\ndata: {raw}\n\n"
            self.send_response(200)
            self.send_header("content-type", "text/event-stream" if fake.mode == "sse"
                             else "application/json")
            self.send_header("mcp-session-id", "s1")
            self.end_headers()
            self.wfile.write(raw.encode())

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    fake.url = f"http://127.0.0.1:{httpd.server_address[1]}/regulatory-radar/mcp"
    yield fake
    httpd.shutdown()


def run(server, tmp_path, *extra):
    out, state = tmp_path / "out.md", tmp_path / "state.json"
    code = wc.main(["--endpoint", server.url, "--out", str(out), "--state", str(state),
                    "--sector", "energy", *extra])
    return code, out.read_text(), state


@pytest.mark.parametrize("mode", ["json", "sse"])
def test_wc1_wc2_free_calls_only_and_countable(server, tmp_path, monkeypatch, mode):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    server.mode = mode
    code, text, _ = run(server, tmp_path, "--jurisdiction", "us",
                        "--jurisdiction", "california")
    assert code == 0
    calls = [b for _h, b in server.requests if b.get("method") == "tools/call"]
    assert [c["params"]["name"] for c in calls] == ["monitor_changes", "monitor_changes"]
    assert [c["params"]["arguments"]["jurisdiction"] for c in calls] == ["us", "california"]
    for headers, body in server.requests:
        assert headers["user-agent"] == "viridis-radar-weekly-check/1"
        assert "authorization" not in {k.lower() for k in headers}
        assert "payment_ref" not in json.dumps(body)
    init = [b for _h, b in server.requests if b.get("method") == "initialize"][0]
    assert init["params"]["clientInfo"] == {"name": "viridis-radar-weekly-check", "version": "1"}
    assert "California SB 253" in text
    assert "https://mcp.viridisconservation.com/radar/brief/us/energy" in text
    assert "First run" in text and "**NEW**" not in text


def test_wc3_new_since_last_run(server, tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    output = tmp_path / "gh_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    server.drop = {"ca-sb253-2026"}
    code, first, state = run(server, tmp_path, "--jurisdiction", "us")
    assert code == 0 and "SB 253" not in first
    keys = json.loads(state.read_text())["keys"]
    assert all(k.startswith("us|") for k in keys)
    server.drop = set()
    code, second, _ = run(server, tmp_path, "--jurisdiction", "us")
    assert code == 0
    new_lines = [line for line in second.splitlines() if "**NEW**" in line]
    assert len(new_lines) == 1 and "SB 253" in new_lines[0]
    assert "1 new since the last run." in second
    assert output.read_text().splitlines()[-1] == "new_count=1"
    code, third, _ = run(server, tmp_path, "--jurisdiction", "us")
    assert "**NEW**" not in third and "0 new since the last run." in third


def test_wc4_refusal_fails_loudly_and_keeps_state(server, tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    code, _, state = run(server, tmp_path, "--jurisdiction", "us")
    before = state.read_text()
    server.refuse = True
    code, text, state = run(server, tmp_path, "--jurisdiction", "us")
    assert code == 1
    assert "Check failed" in text and "daily free limit reached" in text
    assert state.read_text() == before


def test_wc4_unreachable_fails(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    code = wc.main(["--endpoint", "http://127.0.0.1:9/mcp", "--out", str(tmp_path / "o.md"),
                    "--state", str(tmp_path / "s.json")])
    assert code == 1
    assert "could not reach" in (tmp_path / "o.md").read_text()
    assert not (tmp_path / "s.json").exists()


def test_workflow_template_uses_only_free_calls_and_no_secrets():
    text = (SCRIPT.parent / "weekly-climate-rule-check.yml").read_text()
    assert "watch_changes" not in text and "secrets." not in text
    assert "radar_weekly_check.py" in text
    assert "issues: write" in text and "contents: read" in text
