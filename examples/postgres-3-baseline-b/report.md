# WhichMCP: Give my coding agent safe access to our production Postgres: strictly read-only, with a row limit and a query timeout, able to run EXPLAIN on slow queries, plus write the findings to a local markdown file in one folder only.

- mode: savant-baseline
- corpus: 1476 servers, 0 with full README
- prompt tokens: 142602 (estimated locally: 134,191)
- Savant time: 118.2s
- verification: **11/11 checks passed** (0 verified claims found only in READMEs; 0 tool collisions confirmed in 2+ servers)

## Summary
Use S0034 as the production Postgres connection (read-only, row caps, timeouts, secrets not logged), S0035 to analyze the EXPLAIN plan of a slow query offline, and the official S0487 filesystem server, restricted to one folder, to write the findings as markdown. All three are stdio servers; the only credentials are the four POSTGRES_* variables for S0034, and the EXPLAIN-running step is the one gap to verify in S0034's tool list before deploying.

## Selected servers

## Credentials you need
- `POSTGRES_HOST` (io.github.arifulislamat/database-mcp-postgres): S0034
- `POSTGRES_USER` (io.github.arifulislamat/database-mcp-postgres): S0034
- `POSTGRES_PASSWORD` (io.github.arifulislamat/database-mcp-postgres): S0034
- `POSTGRES_DATABASE` (io.github.arifulislamat/database-mcp-postgres): S0034

## Runners-up rejected
- io.github.Eszetael/postgres-mcp-hardened for read-only Postgres: Stricter read-only enforcement (parsed SQL + READ ONLY transaction) and an explicit MCP_STATEMENT_TIMEOUT, but its block says nothing about a row cap, whereas S0034 names row caps and timeouts.
- io.github.tombaldwin/pgman for EXPLAIN: Its block does list EXPLAIN and read-only queries, but it evidences neither a row limit nor a timeout, so it would have to be paired with another Postgres server on the same database.
- io.github.cardinelabs/fs-sandbox-mcp for write markdown in one folder: A good sandboxed alternative (folder allow-list, audit log, dry-run, undo), but the official filesystem server is the one whose block centers on limiting access to allowed directories or client Roots.

## Gaps
- No block in the corpus shows one server that both runs EXPLAIN against a live database and enforces a row limit plus a query timeout. S0034 evidences read-only, row caps and timeouts but its block names no tools, so whether it can execute EXPLAIN is unverified; S0035 only interprets EXPLAIN text offline.
- None of the three selected blocks lists tool names, so tool-name collisions cannot be checked either way.
- S0034 is 'Read-only by default' rather than a hard read-only jail; if you want parsed-SQL refusal plus a READ ONLY transaction, see the S0067 runner-up.
- The folder allow-list for S0487 is passed to the filesystem server as an allowed directory or client Root; the block lists no env var for it.
