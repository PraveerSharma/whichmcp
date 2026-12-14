# Measured runs (14 Dec 2026, SubQ Savant `subq-savant-1.4`)

Each folder holds one real run:
- `report.md`
- `answer.json` (Savant's raw structured answer)
- `verification.json` (every check, plus whether the evidence was in the registry header or only in a README)
- `mcp.json`
- `meta.json` (SubQ `usage`, timing)
- `candidates.json` (the shortlist: ids and names)

Third-party READMEs are not included.

Each run was done once. Savant's temperature is fixed at 1, so a rerun can choose differently. The two Sentry full-context runs chose different Slack servers.

## Task A: read-only production Postgres + one-folder markdown output

> Give my coding agent safe access to our production Postgres: strictly read-only, with a row limit and a query timeout, able to run EXPLAIN on slow queries, plus write the findings to a local markdown file in one folder only.

The shortlist pool was 31,732 of the registry's 90,032 servers matching the task by BM25.

| Run | Candidates in the prompt | Prompt tokens (SubQ) | Time | Picked | Checks passed | Verified facts only in READMEs |
|---|---|---|---|---|---|---|
| `postgres-1-full-3.5M` | 1,476 (1,099 with README) | **3,523,641** | 400 s | YawLabs/postgres-mcp + cardinelabs/fs-sandbox-mcp | **41/41** | **32** |
| `postgres-2-top65-150K` | top 65 (56 with README) | 156,154 | 104 s | Poudel0/postgres-mcp-safe + yarenty/emperor-folder | 22/23 | 16 |
| `postgres-3-baseline-a` | 1,476, descriptions only | 142,602 | 49 s | nothing (empty selection) | 0/0 | 0 |
| `postgres-3-baseline-b` | 1,476, descriptions only | 142,602 | 118 s | 3 servers named in its prose, but the structured selection was empty | 11/11 | 0 |

What the numbers show:
- **Full context.** With 1,476 candidates' READMEs in view, Savant chose the one Postgres server whose README documents all of these:
  - a `BEGIN READ ONLY` transaction
  - `POSTGRES_MAX_ROWS` and `POSTGRES_QUERY_DEADLINE_MS`
  - `pg_explain`
  - `pg_top_queries`, which is how the agent finds which slow queries to EXPLAIN

  It rejected `Poudel0/postgres-mcp-safe` because it "offers no slow-query ranking". That server is the one the 65-candidate run picked.
- **Descriptions only.** Twice, Savant returned no structured selection. In its own words, no block it could see showed a server that runs EXPLAIN and also enforces row and time limits.
- **What the data doesn't settle.** Whether the 3.5M pick is "better" than the 65-candidate pick is a judgement call. What it does show is that the two picks differ, and that the full-context answer is backed by 32 README-only facts that were each checked.

## Task B: Sentry spike → GitHub commit → Linear ticket → Slack summary

The shortlist pool was 7,280 matching servers.

| Run | Candidates | Prompt tokens | Time | Picked | Checks | README-only facts |
|---|---|---|---|---|---|---|
| `sentry-1-full-3.5M` | 2,127 (1,252 with README) | 3,526,675 | 332 s | Sentry, GitHub, Linear (official) + pulsemcp/slack | 25/30 | 7 |
| `sentry-2-baseline` | 2,127, descriptions only | 196,368 | 84 s | the same four | 26/26 | 0 |
| `sentry-0-first-run` | 2,127 (1,252 with README) | 3,526,600 | 515 s | official three + qungtai/slack-mcp | 27/41 | 15 |

The READMEs didn't change the choice here. Official servers exist for all four services, and their one-line descriptions are enough to identify them.

The full-context run added README-only details:
- the `GITHUB_PERSONAL_ACCESS_TOKEN` setup
- the Slack `chat:write` scope
- rejection reasons, e.g. a "50-call free tier" and gateway packs that need their own key

The `sentry-0` run predates the stricter schema (identifier fields with commentary, such as `SENTRY_HOST / SENTRY_URL (optional)`), which is why many of its checks fail.

## Atlas: the Postgres/SQL corner of the registry

`atlas-postgres-2.0M`: `whichmcp atlas --focus "postgres database sql"`.

| Candidates | Prompt tokens | Time | Checks passed |
|---|---|---|---|
| 951 (650 with README) | **2,029,243** | 392 s | **232/232** |

It found:
- **14 capability clusters,** each with a best pick and a reason, e.g. "the only one whose read-only claim rests on parsed SQL plus a role that cannot write".
- **13 near-duplicate groups.** Examples: one project under two registry names, the same README under two package ids, and an old name still listed beside the new one.
- **6 tool names exposed by several servers** (`query`, `list_tables`, `describe_table`, `execute_sql`, ...), each backed by verified quotes. These clash if you load two of those servers together.
- **5 gaps,** e.g. no InfluxDB/TimescaleDB server among the ones it read.

These are ecosystem-level findings. They need every server's README in view together.

In the pick runs, no tool-name collision between chosen servers was confirmed in 2+ servers. WhichMCP reports collisions only when the exact tool name verifies in each server's text.
