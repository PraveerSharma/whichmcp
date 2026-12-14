"""Registry crawl, README fetching and server rendering.

The README carries what the one-line registry description leaves out:
- the tool list
- the required env vars and auth
- the install command
- the transport
- the caveats

Nothing third-party is committed to the repo; it is fetched at run time (see select.py).
"""
from __future__ import annotations

import json
import re
import sys
import time

from pathlib import Path

import requests

REGISTRY = "https://registry.modelcontextprotocol.io/v0/servers"
DATA = Path(__file__).resolve().parent.parent / "data"
README_NAMES = ("README.md", "readme.md", "Readme.md", "README.MD", "README.rst", "README")
UA = {"User-Agent": "whichmcp-corpus-builder"}


def count_tokens(text: str) -> int:
    """Local estimate only. Live runs report SubQ's own usage.prompt_tokens."""
    try:
        import tiktoken

        enc = count_tokens.enc = getattr(count_tokens, "enc", None) or tiktoken.get_encoding("o200k_base")
        return len(enc.encode(text, disallowed_special=()))
    except Exception:
        return len(text) // 4


def fetch_registry(max_pages: int = 5000) -> dict[str, dict]:
    """Page through the registry. Keep only the latest version of each server name."""
    servers: dict[str, dict] = {}
    cursor = None
    for _ in range(max_pages):
        params = {"limit": 100, "version": "latest"}
        if cursor:
            params["cursor"] = cursor
        for attempt in range(4):
            try:
                r = requests.get(REGISTRY, params=params, headers=UA, timeout=60)
                r.raise_for_status()
                break
            except requests.RequestException:
                time.sleep(2 ** attempt)
        else:
            raise SystemExit("registry unreachable")
        page = r.json()
        for item in page.get("servers", []):
            s = item["server"]
            meta = item.get("_meta", {}).get("io.modelcontextprotocol.registry/official", {})
            if meta.get("status") not in (None, "active"):
                continue
            prev = servers.get(s["name"])
            # prefer isLatest, else the most recently published
            key = (bool(meta.get("isLatest")), meta.get("publishedAt", ""))
            if prev is None or key >= prev["_key"]:
                servers[s["name"]] = {**s, "_key": key}
        cursor = page.get("metadata", {}).get("nextCursor")
        if len(servers) and len(servers) % 2000 < 100:
            print(f"  registry: {len(servers)} servers so far", file=sys.stderr)
        if not cursor:
            break
    for s in servers.values():
        s.pop("_key", None)
    return servers


def github_slug(url: str) -> str | None:
    m = re.match(r"https?://github\.com/([^/]+)/([^/#?]+)", url or "")
    return f"{m.group(1)}/{m.group(2).removesuffix('.git')}" if m else None


def fetch_readme(slug: str, subfolder: str = "", token: str | None = None) -> str | None:
    """Try raw.githubusercontent.com, which isn't subject to the 60/hour API limit."""
    base = f"https://raw.githubusercontent.com/{slug}/HEAD/"
    prefixes = [subfolder.strip("/") + "/"] if subfolder else []
    prefixes.append("")
    headers = dict(UA)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    for pre in prefixes:
        for name in README_NAMES:
            try:
                r = requests.get(base + pre + name, headers=headers, timeout=30)
            except requests.RequestException:
                continue
            if r.status_code == 200 and r.text.strip():
                return r.text
    return None


def clean(text: str, cap_chars: int) -> str:
    text = re.sub(r"<img[^>]*>", "", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)  # image badges carry no information
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text[:cap_chars]


def load(path: Path | None = None) -> list[dict]:
    path = path or DATA / "corpus.jsonl"
    if not path.exists():
        path = DATA / "sample_corpus.jsonl"
        print(f"[corpus] {DATA / 'corpus.jsonl'} not built; using the tiny sample fixture", file=sys.stderr)
    return [json.loads(line) for line in path.open() if line.strip()]


def install_hint(rec: dict) -> str:
    parts = []
    for p in rec.get("packages", []):
        env = ", ".join(e.get("name", "") for e in p.get("environmentVariables", []) or [])
        parts.append(f"{p.get('registryType')}:{p.get('identifier')}"
                     f" ({p.get('transport', {}).get('type', 'stdio')})" + (f" env: {env}" if env else ""))
    for r in rec.get("remotes", []):
        parts.append(f"remote {r.get('type')}: {r.get('url')}")
    return "; ".join(parts) or "none listed"


def render(rec: dict, readme: bool = True) -> str:
    """One server block. Empty fields are left out: with ~15K servers, every token counts."""
    lines = [f'<server id="{rec["id"]}" name="{rec["name"]}">']
    if rec.get("title") and rec["title"] != rec["name"]:
        lines.append(f"title: {rec['title']}")
    if rec.get("description"):
        lines.append(f"description: {rec['description']}")
    if rec.get("repo"):
        lines.append(f"repo: {rec['repo']}")
    lines.append(f"install: {install_hint(rec)}")
    if readme and rec.get("readme"):
        lines.append(f"<readme>\n{rec['readme']}\n</readme>")
    return "\n".join(lines) + "\n</server>\n"
