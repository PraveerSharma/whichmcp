"""WhichMCP CLI.

  python -m whichmcp build                    # fetch the registry and READMEs, write data/corpus.jsonl
  python -m whichmcp pick "task ..."          # one Savant request over the whole corpus
  python -m whichmcp pick "task ..." --baseline   # same request, registry descriptions only (no READMEs)
  python -m whichmcp atlas [--focus databases]
  python -m whichmcp stats

With no SUBQ_API_KEY (or with --mock) it runs a labelled offline mock, so the pipeline
can be tested end to end.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from . import corpus as C
from . import core, savant
from .select import build_for_task

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"


def load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                if v.strip():
                    os.environ.setdefault(k.strip(), v.strip())


def mock_pick(task: str, corpus: list[dict]) -> dict:
    """Offline stand-in for Savant: crude keyword overlap. It only tests the plumbing.
    Its picks are NOT what Savant would choose."""
    words = {w for w in re.findall(r"[a-z]{4,}", task.lower())}
    scored = sorted(corpus, key=lambda r: -len(words & set(re.findall(r"[a-z]{4,}", (r["description"] + r["readme"][:3000]).lower()))))
    sel = []
    for r in scored[:3]:
        lines = [l.strip() for l in (r["readme"] or r["description"]).splitlines() if 20 < len(l.strip()) < 180]
        sel.append({"server_id": r["id"], "covers": ["(mock)"], "tools": [],
                    "why": "MOCK: keyword overlap only", "evidence": [{"server_id": r["id"], "quote": lines[0]}] if lines else []})
    env = []
    for r in scored[:3]:
        for p in r.get("packages") or []:
            for e in p.get("environmentVariables") or []:
                if e["name"] in r["readme"]:
                    line = next(l for l in r["readme"].splitlines() if e["name"] in l)
                    env.append({"server_id": r["id"], "name": e["name"], "quote": line.strip()[:180]})
    return {"summary": "MOCK RUN: no Savant call was made. Set SUBQ_API_KEY for a real answer.",
            "capabilities": ["(mock)"], "selected": sel, "collisions": [], "env": env, "rejected": [], "gaps": []}


def task_corpus(task: str, mock: bool, budget: int = 3_400_000):
    """Per-task corpus from the full registry; the fictional fixture if the registry isn't fetched."""
    if (C.DATA / "registry_raw.json.gz").exists() or (C.DATA / "registry_raw.json").exists():
        corpus, stats = build_for_task(task, budget=budget)
    else:
        corpus, stats = C.load(C.DATA / "sample_corpus.jsonl"), {"registry_servers": 0}
    return corpus, stats


def run_pick(args):
    corpus, sel_stats = task_corpus(args.task, args.mock, args.budget)
    packed = core.pack(corpus, readmes=not args.baseline)
    est = C.count_tokens(packed)
    with_readme = sum(1 for r in corpus if r["readme"]) if not args.baseline else 0
    mode = "mock" if (args.mock or not savant.have_key()) else ("savant-baseline" if args.baseline else "savant")
    if mode == "savant" and args.budget < 3_400_000:
        mode = f"savant-top-{len(corpus)}"
    print(f"[whichmcp] {len(corpus)} servers, {with_readme} READMEs, ~{est:,} tokens in ONE request ({mode})", file=sys.stderr)

    meta = {"mode": mode, "servers": len(corpus), "with_readme": with_readme, "est_tokens": est,
            "registry_servers": sel_stats.get("registry_servers"), "bm25_matches": sel_stats.get("bm25_matches"),
            "budget": args.budget}
    if mode == "mock":
        ans = mock_pick(args.task, corpus)
    else:
        user = packed + "\n" + core.PICK_TASK.format(task=args.task)
        res = savant.complete(core.SYSTEM, user, schema=core.PICK_SCHEMA, reasoning_effort=args.effort,
                              cache_key="whichmcp-corpus-v1" + ("-base" if args.baseline else ""))
        ans = savant.parse_json(res["text"])
        meta.update(prompt_tokens=(res["usage"] or {}).get("prompt_tokens"), seconds=res["seconds"], finish_reason=res["finish_reason"],
                    usage=res["usage"], ttft=res["ttft"])
    ver = core.verify_pick(ans, corpus, readmes=not args.baseline)
    cfg = core.mcp_config(ans, corpus)
    out = RUNS / time.strftime("%Y%m%d-%H%M%S-pick")
    out.mkdir(parents=True, exist_ok=True)
    (out / "answer.json").write_text(json.dumps(ans, indent=2))
    (out / "verification.json").write_text(json.dumps(ver, indent=2))
    (out / "mcp.json").write_text(json.dumps(cfg, indent=2))
    (out / "meta.json").write_text(json.dumps({**meta, "task": args.task}, indent=2))
    (out / "candidates.json").write_text(json.dumps([{"id": r["id"], "name": r["name"], "readme": bool(r["readme"])} for r in corpus], indent=1))
    (out / "report.md").write_text(core.report_md(args.task, ans, ver, corpus, meta))
    print((out / "report.md").read_text())
    print(f"[whichmcp] verification {ver['passed']}/{ver['total']} · config -> {out / 'mcp.json'}", file=sys.stderr)


def run_atlas(args):
    corpus, sel_stats = task_corpus(args.focus or "developer tools", args.mock)
    packed = core.pack(corpus)
    focus = f", focusing on {args.focus}" if args.focus else ""
    if args.mock or not savant.have_key():
        print("[whichmcp] atlas needs Savant; the mock only checks packing:", C.count_tokens(packed), "tokens")
        return
    res = savant.complete(core.SYSTEM, packed + "\n" + core.ATLAS_TASK.format(focus=focus),
                          schema=core.ATLAS_SCHEMA, reasoning_effort=args.effort, cache_key="whichmcp-corpus-v1")
    ans = savant.parse_json(res["text"])
    ver = core.verify_atlas(ans, corpus)
    out = RUNS / time.strftime("%Y%m%d-%H%M%S-atlas")
    out.mkdir(parents=True, exist_ok=True)
    (out / "atlas.json").write_text(json.dumps(ans, indent=2))
    (out / "verification.json").write_text(json.dumps(ver, indent=2))
    (out / "meta.json").write_text(json.dumps({"usage": res["usage"], "seconds": res["seconds"], "ttft": res["ttft"],
                                               "focus": args.focus, "servers": len(corpus),
                                               "with_readme": sum(1 for r in corpus if r["readme"]),
                                               **sel_stats}, indent=2))
    print(json.dumps(ans, indent=2)[:6000])
    print(f"[whichmcp] verification {ver['passed']}/{ver['total']} · prompt tokens "
          f"{(res['usage'] or {}).get('prompt_tokens')} · {res['seconds']}s -> {out}", file=sys.stderr)


def run_recheck(args):
    """Re-verify a saved run and rewrite its config, with no new Savant call."""
    d = Path(args.run_dir)
    meta = json.loads((d / "meta.json").read_text())
    ans = json.loads((d / "answer.json").read_text())
    corpus, _ = task_corpus(meta["task"], True, meta.get("budget", 3_400_000))
    saved = d / "candidates.json"
    if saved.exists():
        old = {c["id"]: c["name"] for c in json.loads(saved.read_text())}
        drift = sum(1 for r in corpus if old.get(r["id"]) != r["name"])
        if drift:
            raise SystemExit(f"shortlist changed since the run ({drift} ids differ); not rechecking")
    ver = core.verify_pick(ans, corpus, readmes=meta.get("mode") != "savant-baseline")
    (d / "verification.json").write_text(json.dumps(ver, indent=2))
    (d / "mcp.json").write_text(json.dumps(core.mcp_config(ans, corpus), indent=2))
    (d / "report.md").write_text(core.report_md(meta["task"], ans, ver, corpus, meta))
    print(f"[whichmcp] {d.name}: verification {ver['passed']}/{ver['total']}")


def main(argv=None):
    load_env()
    ap = argparse.ArgumentParser(prog="whichmcp")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build", help="crawl the official MCP Registry (run once)")
    p = sub.add_parser("pick")
    p.add_argument("task")
    p.add_argument("--baseline", action="store_true", help="registry descriptions only, no READMEs")
    p.add_argument("--budget", type=int, default=3_400_000,
                   help="token budget for the shortlist; e.g. 150000 = a small-context control")
    p.add_argument("--mock", action="store_true")
    p.add_argument("--effort", default="high", choices=["low", "high", "max"])
    a = sub.add_parser("atlas")
    a.add_argument("--focus", default="")
    a.add_argument("--mock", action="store_true")
    a.add_argument("--effort", default="high", choices=["low", "high", "max"])
    sub.add_parser("stats")
    rc = sub.add_parser("recheck")
    rc.add_argument("run_dir")
    args = ap.parse_args(argv)
    if args.cmd == "build":
        reg = C.fetch_registry()
        C.DATA.mkdir(exist_ok=True)
        import gzip

        (C.DATA / "registry_raw.json.gz").write_bytes(gzip.compress(json.dumps(reg).encode()))
        stats = {"registry_servers": len(reg), "built_at": time.strftime("%Y-%m-%d %H:%M:%S %z")}
        (C.DATA / "corpus_stats.json").write_text(json.dumps(stats, indent=2))
        print(json.dumps(stats, indent=2))
    elif args.cmd == "pick":
        run_pick(args)
    elif args.cmd == "atlas":
        run_atlas(args)
    elif args.cmd == "recheck":
        run_recheck(args)
    elif args.cmd == "stats":
        p = C.DATA / "corpus_stats.json"
        print(p.read_text() if p.exists() else "no corpus built yet: python -m whichmcp build")


if __name__ == "__main__":
    main()
