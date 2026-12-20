"""VB7: content problems a caller can fix are ValidationErrors on 'content'
with a corrected example — never 'internal error' — and inputs that built
before build identically."""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from src.core import CONTENT_EXAMPLES, build
from src.vg.brain import extract

FIXTURE = os.path.join(os.path.dirname(__file__), "fixture_genome.json")


def _run(payload):
    return asyncio.run(build().process(payload))


def _build(fmt, content):
    return _run({"action": "build", "format": fmt, "content": content})


BAD = [
    # (format, content, words the message must contain)
    ("claude_project_export", json.dumps([{"name": "P", "instructions": "x"}]),
     "one JSON object, got an array"),
    ("claude_project_export", "name: P", "must be JSON text"),
    ("claude_project_export", json.dumps({"name": "P", "instructions": ["a"]}),
     "'instructions' must be a string"),
    ("claude_project_export", json.dumps({"name": "P", "prompt_template": "x"}),
     "expected at least one of instructions/knowledge/tools"),
    ("openai_assistant", json.dumps({"object": "list", "data": []}),
     "expected at least one of instructions/tools/file_ids"),
    ("openai_assistant", json.dumps("an assistant"), "got a string"),
    ("verdigraph_genome", json.dumps({"agent_name": "a"}),
     "initial_nodes is required"),
    ("verdigraph_genome", json.dumps({"agent_name": 7, "initial_nodes": ["n"]}),
     "'agent_name' must be a string"),
    ("verdigraph_genome", json.dumps({"agent_name": "a", "initial_nodes": ["n"],
                                      "safety_axioms": ["x"]}),
     "wrong type or shape"),
]


@pytest.mark.parametrize("fmt,content,words", BAD)
def test_VB7_content_problem_is_a_validation_error(fmt, content, words):
    r = _build(fmt, content)
    assert r["status"] == "error"
    assert r["error_type"] == "ValidationError"
    assert r["field"] == "content"
    assert r["value"] == fmt                      # telemetry: invalid:content:text
    assert "internal error" not in r["message"]
    assert words in r["message"]
    assert CONTENT_EXAMPLES[fmt] in r["message"]  # corrected example


@pytest.mark.parametrize("fmt", sorted(CONTENT_EXAMPLES))
def test_VB7_examples_in_errors_build(fmt):
    r = _build(fmt, CONTENT_EXAMPLES[fmt])
    assert r["status"] == "ok", r
    assert r["data"]["provenance"]["format"] == fmt


def test_VB7_verify_gets_same_error():
    r = _run({"action": "verify", "format": "claude_project_export",
              "content": "[]", "brain_id": "x"})
    assert r["error_type"] == "ValidationError" and r["field"] == "content"


GOOD = [
    ("verdigraph_genome", open(FIXTURE, encoding="utf-8").read()),
    ("claude_project_export", json.dumps({"name": "P", "instructions": "Be kind",
                                          "knowledge": {"k": 1}})),
    ("openai_assistant", json.dumps({"name": "A", "instructions": "x",
                                     "tools": ["code_interpreter"]})),
    ("openai_assistant", json.dumps({"name": 0, "instructions": "x"})),
    ("prompt_list", "hello\nworld"),
    ("prompt_list", "[1, 2"),
]


@pytest.mark.parametrize("fmt,content", GOOD)
def test_VB7_inputs_that_built_before_build_identically(fmt, content):
    r = _build(fmt, content)
    assert r["status"] == "ok", r
    engine = extract(fmt, content.encode("utf-8"))
    assert r["data"]["brain_id"] == engine.brain_id
    assert r["data"]["content_hash"] == engine.content_hash
