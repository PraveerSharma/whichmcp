"""Per-task corpus: from the whole registry down to what fits in one Savant request.

The official MCP Registry holds ~90,000 servers. Their one-line headers alone would come to
more than 4M tokens, so no model can read them all at once. WhichMCP does it in two steps:

1. A cheap BM25 prefilter scores every server's name, title and description against the task.
   This runs locally and takes seconds.
2. Full READMEs for the top candidates are fetched (cached on disk) and packed in rank order
   until the token budget (~3.4M) is used. Savant then compares all of them in ONE request.

The prefilter only decides who gets into the room. The choosing, the comparing and the
collision checks happen in Savant, with every candidate's full docs visible together.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .corpus import DATA, clean, count_tokens, fetch_readme, github_slug, render

CACHE = DATA / "readme_cache"
STOP = set("the a an and or to of for in on with by from your you my is are be it this that as at "
           "mcp server servers model context protocol tool tools api".split())


def tokenize(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in STOP]


def name_terms(name: str) -> str:
    """'io.github.getsentry/sentry-mcp' -> 'getsentry sentry-mcp'. Namespace prefixes like
    io.github. appear in tens of thousands of names and would drown the real signal."""
    ns, _, server = name.partition("/")
    owner = ns.split(".")[-1] if ns.startswith(("io.github.", "io.gitlab.")) else ns.split(".")[-1]
    return f"{owner} {server}"


def load_registry() -> dict:
    import gzip

    gz, plain = DATA / "registry_raw.json.gz", DATA / "registry_raw.json"
    if gz.exists():
        return json.loads(gzip.decompress(gz.read_bytes()))
    if plain.exists():
        return json.loads(plain.read_text())
    raise SystemExit("registry not fetched yet: python -m whichmcp build")


def bm25_rank(task: str, reg: dict, k1: float = 1.2, b: float = 0.75) -> list[tuple[float, str]]:
    q = set(tokenize(task))
    docs = {}
    for name, s in reg.items():
        docs[name] = tokenize(f"{name_terms(name)} {s.get('title', '')} {s.get('description', '')}")
    n = len(docs)
    avg = sum(len(d) for d in docs.values()) / max(n, 1)
    df = Counter(t for d in docs.values() for t in set(d) if t in q)
    scores = []
    for name, d in docs.items():
        tf = Counter(t for t in d if t in q)
        if not tf:
            continue
        sc = 0.0
        for t, f in tf.items():
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            sc += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * len(d) / avg))
        s = reg[name]
        if s.get("packages"):
            sc *= 1.15  # installable servers can be wired into a config
        scores.append((sc, name))
    scores.sort(reverse=True)
    return scores


def cached_readme(slug: str, sub: str) -> str | None:
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / (hashlib.sha1(f"{slug}|{sub}".encode()).hexdigest() + ".json")
    if f.exists():
        try:
            return json.loads(f.read_text())["text"]
        except (ValueError, KeyError):
            pass  # partial write from an earlier run; refetch
    text = fetch_readme(slug, sub)
    text = clean(text, 24_000) if text else text  # store only what we would ever pack
    try:
        f.write_text(json.dumps({"slug": slug, "sub": sub, "text": text}))
    except OSError:  # disk full or read-only: the cache is optional
        f.unlink(missing_ok=True)
    return text


def build_for_task(task: str, budget: int = 3_400_000, readme_cap: int = 24_000,
                   max_candidates: int = 4000, workers: int = 8) -> tuple[list[dict], dict]:
    reg = load_registry()
    all_ranked = bm25_rank(task, reg)
    ranked = all_ranked[:max_candidates]
    names = [n for _, n in ranked]

    def get(name):
        repo = reg[name].get("repository") or {}
        slug = github_slug(repo.get("url", ""))
        return cached_readme(slug, repo.get("subfolder", "") or "") if slug else None

    readmes: dict[str, str | None] = {}
    total, records = 0, []
    # Fetch in batches, in rank order, and stop once the budget is full.
    with ThreadPoolExecutor(workers) as pool:
        for start in range(0, len(names), 200):
            batch = names[start:start + 200]
            for name, text in zip(batch, pool.map(get, batch)):
                readmes[name] = text
            for name in batch:
                s = reg[name]
                rec = {"id": f"S{len(records):04d}", "name": name, "title": s.get("title", ""),
                       "description": s.get("description", ""),
                       "repo": (s.get("repository") or {}).get("url", ""),
                       "website": s.get("websiteUrl", ""), "packages": s.get("packages", []),
                       "remotes": s.get("remotes", []),
                       "readme": clean(readmes.get(name) or "", readme_cap)}
                t = count_tokens(render(rec))
                if total + t > budget:
                    rec["readme"] = ""
                    t = count_tokens(render(rec))
                    if total + t > budget:
                        break
                total += t
                records.append(rec)
            else:
                print(f"  [select] {len(records)} candidates, ~{total:,} tokens", file=sys.stderr)
                continue
            break
    stats = {"registry_servers": len(reg), "bm25_matches": len(all_ranked),
             "candidates_in_prompt": len(records),
             "candidates_with_full_readme": sum(1 for r in records if r["readme"]),
             "est_tokens": total, "budget": budget}
    return records, stats
