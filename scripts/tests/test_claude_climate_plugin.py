"""CP1-CP7: the Claude climate plugin is ready for the plugin directory.

CP1 the manifest is complete, its name is well formed and unreserved, and the
    marketplace lists it from the same folder.
CP2 every server is ours, remote, over https, with a type and no key or header.
CP3 the README is long enough, names every server and skill, and says what is
    sent where; a license file ships.
CP4 skills have a name matching the folder, a one-line description, and call
    only tools those servers have.
CP5 the words buyers search are in the text the directory searches.
CP6 the report skill sends the applicability record compile_disclosure needs,
    and asks for the audit hash with every result.
CP7 no price, sale or payment wording, and nothing that runs on the computer.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "viridis-climate"
MANIFEST = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
SERVERS = json.loads((PLUGIN / ".mcp.json").read_text())["mcpServers"]
README = (PLUGIN / "README.md").read_text()
SKILLS = sorted((PLUGIN / "skills").iterdir())
AGENT = {"carbon-footprint": "ghg-ledger", "climate-rules": "regulatory-radar",
         "climate-report": "disclosure-compiler"}


def test_cp1_manifest_and_marketplace():
    for key in ("name", "displayName", "version", "description", "author",
                "homepage", "repository", "license", "keywords"):
        assert MANIFEST[key], key
    assert re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?", MANIFEST["name"])
    assert not re.search(r"claude|anthropic|official|plugin|mcp",
                         MANIFEST["name"] + MANIFEST["displayName"], re.I)
    listed = {p["name"]: p["source"] for p in json.loads(
        (ROOT / ".claude-plugin" / "marketplace.json").read_text())["plugins"]}
    assert listed[MANIFEST["name"]] == "./plugins/viridis-climate"


def test_cp2_servers():
    assert set(SERVERS) == set(AGENT)
    for name, server in SERVERS.items():
        assert server == {"type": "http", "url":
                          f"https://mcp.viridisconservation.com/directory/{AGENT[name]}/mcp"}


def test_cp3_readme_and_license():
    assert len(re.sub(r"```.*?```", "", README, flags=re.S).split()) >= 40
    for name in [*SERVERS, *(s.name for s in SKILLS)]:
        assert f"`{name}`" in README, name
    assert "is sent to that server" in README and "/privacy" in README
    assert (PLUGIN / "LICENSE").read_text().strip()


def test_cp4_skills_call_real_tools():
    tools = set()
    for agent in AGENT.values():
        source = (ROOT / f"{agent}-agent" / "adapters" / "mcp_server.py").read_text()
        tools |= set(re.findall(r"(?:async )?def ([a-z]\w+)\(", source))
    assert len(SKILLS) == 2
    for skill in SKILLS:
        text = (skill / "SKILL.md").read_text()
        front = text.split("---")[1]
        assert f"\nname: {skill.name}\n" in front
        assert len(re.findall(r"^description: .{40,}$", front, re.M)) == 1
        named = {w for w in re.findall(r"`([a-z]+_[a-z_]+)`", text)} - {"ghg_result", "audit_sha256"}
        assert named and named <= tools, named - tools
        assert "watch_changes" not in text and "build_evidence_pack" not in text


def test_cp5_buyer_words():
    text = (MANIFEST["displayName"] + " " + MANIFEST["description"]).lower()
    for phrase in ("carbon footprint calculator", "climate disclosure", "sb 253",
                   "csrd", "scope 1, 2 and 3", "ghg", "greenhouse gas",
                   "emissions", "sustainability report", "climate rules",
                   "climate reporting"):
        assert phrase in text, phrase


def test_cp6_report_step_matches_the_compiler():
    text = (PLUGIN / "skills" / "carbon-footprint-report" / "SKILL.md").read_text()
    core = (ROOT / "disclosure-compiler-agent" / "src" / "core.py").read_text()
    assert "framework applicability must be supplied explicitly" in core
    for word in ("applicability", "framework", "applies", "reason", "force",
                 "audit_sha256", "verify_result"):
        assert f"`{word}`" in text, word


def test_cp7_nothing_sold_nothing_run():
    for path in PLUGIN.rglob("*"):
        if path.is_dir() or path.name == "LICENSE":
            continue
        assert path.suffix in (".md", ".json", ".svg"), path
        text = re.sub(r"\$1\.\d billion", "", path.read_text().lower())
        assert not re.search(r"\$\d|subscri|checkout|x402|usdc|stripe|upgrade|authorization|bearer", text), path
    assert not {"hooks", "commands", "agents"} & {p.name for p in PLUGIN.iterdir()}
