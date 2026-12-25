"""GP1-GP4: the Google packages (Antigravity plugin, Gemini CLI extension) agree.

GP1 both list the same servers, over https, with the key each client reads.
GP2 the manifest has every field the Antigravity Marketplace asks for.
GP3 every file it names exists, and each skill's name matches its folder.
GP4 no price, sale or payment wording, and no key or header.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "viridis"


def load(path):
    return json.loads(path.read_text())


def test_gp1_same_servers():
    agy = load(PLUGIN / "mcp_config.json")["mcpServers"]
    cli = load(ROOT / "gemini-extension.json")
    assert {k: v["serverUrl"] for k, v in agy.items()} == {k: v["httpUrl"] for k, v in cli["mcpServers"].items()}
    assert len(agy) == 8 and all(v["serverUrl"].startswith("https://") for v in agy.values())
    manifest = load(PLUGIN / "plugin.json")
    assert (cli["name"], cli["version"], cli["description"]) == (
        manifest["name"], manifest["version"], manifest["description"])


def test_gp2_marketplace_fields():
    m = load(PLUGIN / "plugin.json")
    assert all(m[k] for k in ("name", "displayName", "description", "version", "logo", "suggestedPrompts", "author"))
    assert 120 <= len(m["description"]) <= 160 and len(m["suggestedPrompts"]) == 3
    assert not re.search(r"\b(plugin|mcp|gemini|antigravity)\b", m["displayName"], re.I)


def test_gp3_files_exist():
    assert (PLUGIN / load(PLUGIN / "plugin.json")["logo"]).exists() and (PLUGIN / "README.md").exists()
    skills = sorted((PLUGIN / "skills").iterdir())
    assert len(skills) == 2
    for skill in skills:
        assert f"\nname: {skill.name}\n" in (skill / "SKILL.md").read_text()


def test_gp4_nothing_sold_and_no_keys():
    for path in [ROOT / "gemini-extension.json", *PLUGIN.rglob("*.md"), *PLUGIN.glob("*.json")]:
        text = path.read_text().lower().replace("$1.2 billion", "")
        assert not re.search(r"\$\d|subscri|checkout|x402|usdc|stripe|upgrade|authorization|bearer", text), path
