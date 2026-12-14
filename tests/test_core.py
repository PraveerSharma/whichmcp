import json
from pathlib import Path

from whichmcp import core
from whichmcp.cli import mock_pick

FIX = Path(__file__).resolve().parent.parent / "data" / "sample_corpus.jsonl"
CORPUS = [json.loads(l) for l in FIX.open()]


def good_answer():
    return {
        "summary": "notes + tickets",
        "capabilities": ["search notes", "file tickets"],
        "selected": [
            {"server_id": "S0000", "covers": ["search notes"], "tools": ["search_notes"], "why": "x",
             "evidence": [{"server_id": "S0000", "quote": "full-text search over markdown notes"}]},
            {"server_id": "S0001", "covers": ["file tickets"], "tools": ["create_ticket", "search"], "why": "x",
             "evidence": [{"server_id": "S0001", "quote": "Export TICKETS_TOKEN with a personal access token"}]},
        ],
        "collisions": [{"tool": "search", "server_ids": ["S0001", "S0002"], "resolution": "prefix"}],
        "env": [{"server_id": "S0001", "name": "TICKETS_TOKEN", "required": True, "note": "", "quote": "Export TICKETS_TOKEN with a personal access token before starting the server."}],
        "rejected": [{"server_id": "S0002", "capability": "search notes", "reason": "web only"}],
        "gaps": [],
    }


def test_verify_passes_real_quotes():
    v = core.verify_pick(good_answer(), CORPUS)
    assert v["passed"] == v["total"] > 0


def test_verify_catches_invented_server_and_quote():
    a = good_answer()
    a["selected"].append({"server_id": "S9999", "covers": [], "tools": ["teleport"], "why": "",
                          "evidence": [{"server_id": "S0000", "quote": "supports quantum sync"}]})
    v = core.verify_pick(a, CORPUS)
    bad = {c["kind"] for c in v["checks"] if not c["ok"]}
    assert {"server exists", "quote", "tool named in README"} <= bad


def test_config_comes_from_registry_metadata():
    cfg = core.mcp_config(good_answer(), CORPUS)["mcpServers"]
    assert cfg["notes"] == {"command": "npx", "args": ["-y", "@example/notes-mcp@1.0.0"], "env": {"NOTES_DIR": "<NOTES_DIR>"}}
    assert cfg["tickets"]["command"] == "uvx"


def test_pack_contains_every_server_once():
    packed = core.pack(CORPUS)
    assert packed.count("<server id=") == len(CORPUS)
    assert "<readme>" in packed and "<readme>" not in core.pack(CORPUS, readmes=False)


def test_mock_answer_verifies():
    v = core.verify_pick(mock_pick("search my notes and file tickets", CORPUS), CORPUS)
    assert v["passed"] == v["total"]
