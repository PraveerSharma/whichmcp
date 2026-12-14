"""Prompts, verification and config emission.

Savant does the reading and the choosing. Code does everything that can be checked:
- Server IDs must exist in the corpus.
- Every quoted line must appear verbatim in that server's README.
- Every env var and tool name must appear in that server's text.
- The final MCP config is built from registry package metadata, never from model output.
"""
from __future__ import annotations

import json
import re

from .corpus import install_hint, render

SYSTEM = """You are WhichMCP. In this one request you hold the full text of every MCP server in the \
official MCP Registry: name, description, install metadata and, for most of them, the whole README.
Rules:
- Use only servers in the corpus, referenced by their id (e.g. S0123).
- Every claim about a server must be backed by an exact quote copied from that server's block. \
Quotes are checked by string match, so copy them exactly. Keep each one under 200 characters.
- Prefer servers whose README shows the tools and install steps. Say so when a server is a stub.
- If the corpus has no server for a step, say so in gaps. Never invent one.
- Identifier fields (tools, env names, collision tool) hold ONE exact identifier as written in the \
server's block, e.g. `create_issue` or `SENTRY_AUTH_TOKEN`. No slashes, no parentheses, no \
commentary. If a README names no tools, leave tools empty and say so in `why`. Notes go in `note`."""

PICK_TASK = """TASK FROM THE USER:
{task}

Do this across the WHOLE corpus, not just the first plausible match:
1. Break the task into the concrete capabilities an agent needs.
2. For each capability, compare ALL servers that could provide it. Choose the best one, judging by \
tool coverage, auth burden, maintenance signals in the README, and transport.
3. Return the SMALLEST set of servers that covers every step.
4. Check the chosen set together. Flag tool-name collisions (two servers exposing the same tool \
name), overlapping servers that should be dropped, and conflicting requirements.
5. List every env var or credential the user must supply, each with a quote showing where the README asks for it.
6. Name the strongest runner-up you rejected for each capability and say why."""

ATLAS_TASK = """Map the whole MCP ecosystem in this corpus{focus}.
Return:
- capability clusters, each with its member server ids and a one-line verdict on the best pick
- near-duplicate groups: servers that do the same job with the same tools
- tool-name collisions: the same tool name exposed by different servers, with quotes
- gaps: jobs developers clearly need where the registry has nothing solid
Every server reference must be an id from the corpus, backed by a quote."""

QUOTE = {"type": "object", "additionalProperties": False,
         "properties": {"server_id": {"type": "string"}, "quote": {"type": "string"}},
         "required": ["server_id", "quote"]}

PICK_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["capabilities", "selected", "collisions", "env", "rejected", "gaps", "summary"],
    "properties": {
        "summary": {"type": "string"},
        "capabilities": {"type": "array", "items": {"type": "string"}},
        "selected": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["server_id", "covers", "tools", "why", "evidence"],
            "properties": {
                "server_id": {"type": "string"},
                "covers": {"type": "array", "items": {"type": "string"}},
                "tools": {"type": "array", "items": {"type": "string"},
                          "description": "exact tool identifiers named in this server's block; empty if none"},
                "why": {"type": "string"},
                "evidence": {"type": "array", "items": QUOTE},
            }}},
        "collisions": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["tool", "server_ids", "resolution"],
            "properties": {"tool": {"type": "string", "description": "one exact tool identifier exposed by every listed server"},
                           "server_ids": {"type": "array", "items": {"type": "string"}},
                           "resolution": {"type": "string"}}}},
        "env": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["server_id", "name", "required", "note", "quote"],
            "properties": {"server_id": {"type": "string"},
                           "name": {"type": "string", "description": "bare variable name, e.g. SENTRY_AUTH_TOKEN"},
                           "required": {"type": "boolean"}, "note": {"type": "string"},
                           "quote": {"type": "string"}}}},
        "rejected": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["server_id", "capability", "reason"],
            "properties": {"server_id": {"type": "string"}, "capability": {"type": "string"},
                           "reason": {"type": "string"}}}},
        "gaps": {"type": "array", "items": {"type": "string"}},
    },
}

ATLAS_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["clusters", "duplicates", "collisions", "gaps"],
    "properties": {
        "clusters": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["capability", "server_ids", "best", "verdict"],
            "properties": {"capability": {"type": "string"},
                           "server_ids": {"type": "array", "items": {"type": "string"}},
                           "best": {"type": "string"}, "verdict": {"type": "string"}}}},
        "duplicates": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["server_ids", "note"],
            "properties": {"server_ids": {"type": "array", "items": {"type": "string"}},
                           "note": {"type": "string"}}}},
        "collisions": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["tool", "evidence"],
            "properties": {"tool": {"type": "string"}, "evidence": {"type": "array", "items": QUOTE}}}},
        "gaps": {"type": "array", "items": {"type": "string"}},
    },
}


def pack(corpus: list[dict], readmes: bool = True) -> str:
    return "<corpus>\n" + "".join(render(r, readme=readmes) for r in corpus) + "</corpus>\n"


def _norm(s: str) -> str:
    s = s.replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip().lower()


def _haystack(rec: dict, readme: bool = True) -> str:
    return _norm(render(rec, readme=readme))


def verify_pick(ans: dict, corpus: list[dict], readmes: bool = True) -> dict:
    """Check claims against exactly the text Savant was shown (no READMEs in baseline mode)."""
    by_id = {r["id"]: r for r in corpus}
    hay = {}

    def text(sid):
        if sid not in hay:
            hay[sid] = _haystack(by_id[sid], readmes) if sid in by_id else ""
        return hay[sid]

    checks = []
    heads = {}

    def head(sid):
        if sid not in heads:
            heads[sid] = _haystack(by_id[sid], False) if sid in by_id else ""
        return heads[sid]

    def check(kind, sid, needle, ok):
        c = {"kind": kind, "server_id": sid, "value": needle[:160], "ok": bool(ok)}
        if ok and kind != "server exists" and kind != "rejected server exists":
            c["source"] = "header" if _norm(needle) in head(sid) else "readme"
        checks.append(c)

    for s in ans.get("selected", []):
        sid = s["server_id"]
        check("server exists", sid, sid, sid in by_id)
        for q in s.get("evidence", []):
            check("quote", q["server_id"], q["quote"], q["server_id"] in by_id and _norm(q["quote"]) in text(q["server_id"]))
        for t in s.get("tools", []):
            check("tool named in README", sid, t, _norm(t) in text(sid))
    for e in ans.get("env", []):
        sid = e["server_id"]
        check("env var named", sid, e["name"], _norm(e["name"]) in text(sid))
        check("env quote", sid, e["quote"], _norm(e["quote"]) in text(sid))
    confirmed = 0
    for c in ans.get("collisions", []):
        hits = 0
        for sid in c.get("server_ids", []):
            ok = _norm(c["tool"]) in text(sid)
            hits += ok
            check("collision tool named", sid, c["tool"], ok)
        confirmed += hits >= 2  # a clash counts only if the exact name verifies in 2+ servers
    for r in ans.get("rejected", []):
        check("rejected server exists", r["server_id"], r["server_id"], r["server_id"] in by_id)
    passed = sum(c["ok"] for c in checks)
    readme_only = sum(1 for c in checks if c.get("source") == "readme")
    return {"passed": passed, "total": len(checks), "readme_only_verified": readme_only,
            "collisions_confirmed": confirmed, "checks": checks}


def verify_atlas(ans: dict, corpus: list[dict]) -> dict:
    ids = {r["id"] for r in corpus}
    by_id = {r["id"]: r for r in corpus}
    checks = []
    for c in ans.get("clusters", []):
        for sid in c["server_ids"] + [c["best"]]:
            checks.append({"kind": "server exists", "server_id": sid, "value": sid, "ok": sid in ids})
    for d in ans.get("duplicates", []):
        for sid in d["server_ids"]:
            checks.append({"kind": "server exists", "server_id": sid, "value": sid, "ok": sid in ids})
    for c in ans.get("collisions", []):
        for q in c["evidence"]:
            ok = q["server_id"] in by_id and _norm(q["quote"]) in _haystack(by_id[q["server_id"]])
            checks.append({"kind": "quote", "server_id": q["server_id"], "value": q["quote"][:160], "ok": ok})
    return {"passed": sum(c["ok"] for c in checks), "total": len(checks), "checks": checks}


def mcp_config(ans: dict, corpus: list[dict]) -> dict:
    """Build an mcpServers block (Claude Code / Claude Desktop / Cursor shape) from registry
    metadata only. The model chooses which servers; it never writes the commands."""
    by_id = {r["id"]: r for r in corpus}
    asked = {}
    for e in ans.get("env", []):
        if e.get("required", True):  # optional vars stay out: a placeholder value would misconfigure
            asked.setdefault(e["server_id"], set()).add(e["name"].strip())
    out, notes = {}, []
    for s in ans.get("selected", []):
        rec = by_id.get(s["server_id"])
        if not rec:
            continue
        key = rec["name"].split("/")[-1]
        pkg = next(iter(rec.get("packages") or []), None)
        remote = next(iter(rec.get("remotes") or []), None)
        # env = what the registry marks required, plus what Savant asked for (when the README names it)
        hay = _haystack(rec)
        want = {e["name"] for e in (pkg or {}).get("environmentVariables") or [] if e.get("isRequired")}
        want |= {n for n in asked.get(s["server_id"], set()) if re.fullmatch(r"[A-Z][A-Z0-9_]+", n) and n.lower() in hay}
        env = {n: f"<{n}>" for n in sorted(want)}
        if pkg and pkg.get("registryType") in ("npm", "pypi"):
            ident = pkg["identifier"] + (f"@{pkg['version']}" if pkg.get("version") and pkg["registryType"] == "npm" else "")
            cmd = "npx" if pkg["registryType"] == "npm" else "uvx"
            args = ["-y", ident] if cmd == "npx" else [pkg["identifier"]]
            out[key] = {"command": cmd, "args": args, **({"env": env} if env else {})}
        elif pkg and pkg.get("registryType") == "oci":
            flags = [x for n in sorted(env) for x in ("-e", n)]
            out[key] = {"command": "docker", "args": ["run", "-i", "--rm", *flags, pkg["identifier"]],
                        **({"env": env} if env else {})}
        elif remote:
            out[key] = {"type": "http" if "http" in remote.get("type", "") else remote.get("type"),
                        "url": remote.get("url")}
        else:
            notes.append(f"{rec['name']}: no package or remote in the registry; see {rec.get('repo')}")
    return {"mcpServers": out, "_notes": notes}


def report_md(task: str, ans: dict, ver: dict, corpus: list[dict], meta: dict) -> str:
    by_id = {r["id"]: r for r in corpus}
    name = lambda sid: by_id.get(sid, {}).get("name", f"{sid} (NOT IN CORPUS)")
    L = [f"# WhichMCP: {task}", "",
         f"- mode: {meta['mode']}",
         f"- corpus: {meta['servers']} servers, {meta['with_readme']} with full README",
         f"- prompt tokens: {meta.get('prompt_tokens') or 'n/a'} (estimated locally: {meta['est_tokens']:,})",
         f"- Savant time: {meta.get('seconds', 'n/a')}s",
         f"- verification: **{ver['passed']}/{ver['total']} checks passed** "
         f"({ver.get('readme_only_verified', 0)} verified claims found only in READMEs; "
         f"{ver.get('collisions_confirmed', 0)} tool collisions confirmed in 2+ servers)", "",
         "## Summary", ans.get("summary", ""), "", "## Selected servers"]
    for s in ans.get("selected", []):
        rec = by_id.get(s["server_id"], {})
        L += [f"### {name(s['server_id'])}", f"- covers: {', '.join(s['covers'])}",
              f"- tools: {', '.join(s['tools'])}", f"- install: {install_hint(rec) if rec else '?'}",
              f"- why: {s['why']}"]
        L += [f"  > {q['quote']}" for q in s.get("evidence", [])]
    if ans.get("collisions"):
        L += ["", "## Tool-name collisions"]
        L += [f"- `{c['tool']}` in {', '.join(name(i) for i in c['server_ids'])}: {c['resolution']}" for c in ans["collisions"]]
    if ans.get("env"):
        L += ["", "## Credentials you need"]
        L += [f"- `{e['name']}` ({name(e['server_id'])}){'' if e.get('required', True) else ' optional'}"
              + (f": {e['note']}" if e.get("note") else "") for e in ans["env"]]
    if ans.get("rejected"):
        L += ["", "## Runners-up rejected"]
        L += [f"- {name(r['server_id'])} for {r['capability']}: {r['reason']}" for r in ans["rejected"]]
    if ans.get("gaps"):
        L += ["", "## Gaps"] + [f"- {g}" for g in ans["gaps"]]
    bad = [c for c in ver["checks"] if not c["ok"]]
    if bad:
        L += ["", "## Failed checks"] + [f"- {c['kind']} · {c['server_id']} · {c['value']}" for c in bad]
    return "\n".join(L) + "\n"
