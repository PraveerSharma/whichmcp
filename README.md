# WhichMCP

**Pick the MCP servers for your agent by reading their docs side by side.** You describe what your agent needs to do. WhichMCP:
1. Searches the official MCP Registry (90,032 servers on 14 Dec 2026).
2. Gathers the top 1,000 to 2,000 candidates for your task, over a thousand of them with their full README.
3. Sends all of that (~3.5M tokens) to SubQ Savant in **one request**.

Savant returns the smallest set of servers that covers the job, every credential you'll need, and the runners-up it rejected, with the reasons. Code then checks every server, quote, tool name and env var against the source text, and writes an `mcp.json` you can paste into Claude Code, Cursor or OpenCode.

Example (`examples/postgres-1-full-3.5M`):
- **Task:** "safe access to production Postgres: strictly read-only, row limit, query timeout, EXPLAIN on slow queries, findings to one folder".
- **Input:** 1,476 candidates, **3,523,641 prompt tokens**, one call.
- **Picks:** a Postgres server whose README documents a `BEGIN READ ONLY` transaction, `POSTGRES_MAX_ROWS`, a query deadline, `pg_explain` and `pg_top_queries`, plus a folder-sandboxed file server.
- **Rejected:** a close runner-up, for lacking slow-query ranking.
- **Checks:** 41/41 passed, and 32 of those facts appear only in READMEs, not in the registry's one-line descriptions.

Built for the Contextmaxxing Competition by the maker of [agentpedia.codes](https://agentpedia.codes), a directory of MCP servers and coding-agent guides.

## Why this needs long context

The registry is large and noisy. For one job ("post to Slack") there are dozens of servers, most with near-identical one-line descriptions. The facts that decide the choice live in the READMEs:
- which tools the server really exposes
- what auth it wants
- whether it's a stub
- whether it enforces the limits you care about

Choosing tools is a **comparison** problem, not a lookup:
1. Weigh every candidate for each step against the others.
2. Choose a minimal set.
3. Check the chosen servers against each other.

Top-k retrieval hands a model a few chunks, so it can't do steps 1 and 3. The measured runs below include that comparison: a 65-candidate, 150K-token control.

WhichMCP puts thousands of candidates' full docs in front of Savant together. Even 4M tokens can't hold the whole registry (its one-line headers alone pass that), so the pipeline has two stages:

| Stage | What | Who |
|---|---|---|
| 1. Shortlist | BM25 over the name, title and description of all 90,032 registry servers, run locally in seconds. Takes the top matches in rank order, fetching each one's README from GitHub (cached), until a ~3.4M-token budget is full. | code (`whichmcp/select.py`) |
| 2. Decide | One request with every candidate's full block. Break the task into capabilities, compare all candidates per capability, choose the minimal set, check the chosen servers against each other, list credentials, explain rejections. JSON-schema structured output. | **SubQ Savant** (`subq-savant-1.4`) |
| 3. Check | Every server ID, quote, tool name and env var is string-matched against the source text. | code (`core.verify_pick`) |
| 4. Wire | `mcp.json` is built from registry package metadata (npm/pypi/oci/remote). The model never writes commands. | code (`core.mcp_config`) |

The shortlist only decides who gets into the room. It's deliberately wide: over a thousand servers, not five. All the judgement happens in Savant, with every candidate's docs side by side.

## How Savant is used

- **Endpoint:** `POST https://api.subq.ai/v1/chat/completions` through the OpenAI SDK.
- **Request settings:**
  - `model=subq-savant-1.4`, `reasoning_effort=high`, streamed
  - `max_tokens=64000`, because reasoning tokens count toward it
  - no `temperature` (Savant fixes it at 1)
  - `prompt_cache_key` set; no cache hits were observed in these runs (`cached_tokens: 0`)
- **Retries:** 429s back off with jitter, since SubQ sends no Retry-After.
- **Output:** structured JSON. Schemas are in `whichmcp/core.py`.
- **Prompt:** one system message plus one user message, holding the entire candidate corpus as `<server id=… name=…>` blocks and the task.

### Measured runs (14 Dec 2026)

| Task | Run | Prompt tokens (SubQ) | Time | Checks passed | Verified facts only in READMEs |
|---|---|---|---|---|---|
| Read-only Postgres + one-folder output | full: 1,476 candidates | **3,523,641** | 400 s | **41/41** | **32** |
| | top 65 candidates with READMEs | 156,154 | 104 s | 22/23 | 16 |
| | descriptions only, 2 runs | 142,602 | 49 / 118 s | no structured pick either time | 0 |
| Sentry → GitHub → Linear → Slack | full: 2,127 candidates | 3,526,675 | 332 s | 25/30 | 7 |
| | descriptions only | 196,368 | 84 s | 26/26 (same four servers) | 0 |

Atlas over the Postgres/SQL slice: 951 candidates, **2,029,243 prompt tokens**, 392 s, **232/232 checks passed**. It found:
- 14 capability clusters
- 13 near-duplicate groups (e.g. one repo under two registry names)
- 6 tool names exposed by several servers (`query`, `list_tables`, `execute_sql`, ...), each backed by verified quotes

**How to read this.**
- **Where long context matters.** When the deciding facts live in READMEs, the full-context run gives a different, evidence-backed answer. That covers safety flags, limits and which tools really exist (Postgres).
- **Where it doesn't.** When official servers exist and their names say it all (Sentry/GitHub/Linear/Slack), a descriptions-only prompt picks the same set, and the long context adds setup detail rather than a different choice.
- **Caveat.** Each row is one run, and Savant's temperature is fixed at 1. Details and raw outputs are in [`examples/`](examples/).
- **Latency.** Time to first token for a 3.5M-token prompt was 309 to 487 s at `reasoning_effort=high`.

## Quick start

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env          # paste your SUBQ_API_KEY (console.subq.ai/api-keys)
.venv/bin/python -m whichmcp build        # crawl the registry once (~20 min) -> data/registry_raw.json.gz
.venv/bin/python -m whichmcp pick "When a Sentry error spikes, find the commit on GitHub, open a Linear ticket and post to Slack"
.venv/bin/python -m whichmcp pick "..." --baseline   # same candidates, descriptions only
.venv/bin/python -m whichmcp pick "..." --budget 150000  # small-context control: top ~65 with READMEs
.venv/bin/python -m whichmcp recheck runs/<run>        # re-verify a saved run, no API call
.venv/bin/python -m whichmcp atlas --focus "postgres database sql"  # clusters, duplicates, shared tool names, gaps
./demo.sh                                            # the demo sequence
```

Each run writes these files to `runs/<timestamp>/`:
- `report.md`
- `answer.json`
- `verification.json`
- `mcp.json`
- `meta.json`, with token usage and timing

**No key?** Everything runs as a clearly labelled **mock**: the same shortlist and README fetch, but no Savant call. Without a fetched registry it falls back to a tiny fictional fixture in `data/sample_corpus.jsonl`.

Tests: `.venv/bin/python -m pytest -q`

## Limits, honestly

- Savant is a preview model. A 3.5M-token request took 5 to 8 minutes before the first token at `reasoning_effort=high`.
- Picks vary between runs (temperature is fixed at 1).
- In `pick`, collisions are reported only when the exact tool name verifies in 2+ servers. None was confirmed in the pick runs above. `atlas` found 6 shared tool names across the Postgres slice.
- The BM25 shortlist can miss a server whose description uses different words from your task. The shortlist is wide to limit this, but it isn't zero.
- The registry includes many auto-generated or stub entries. WhichMCP shows them rather than hiding them, and `atlas` groups the duplicates.
- Only GitHub-hosted READMEs are fetched. Remote-only servers (often official hosted ones) still appear, with registry metadata only.
- Passing verification means quotes are real, not that the choice is right. Read the rejected runners-up.

## Data and credits

- Server metadata comes from the [official MCP Registry](https://registry.modelcontextprotocol.io).
- READMEs are fetched at run time from each server's own GitHub repository and belong to their authors. Third-party content is not committed to this repo.
- Built with [SubQ Savant](https://subq.ai). #BuiltWithSavant

License: MIT
