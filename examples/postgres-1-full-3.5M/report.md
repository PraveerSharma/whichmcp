# WhichMCP: Give my coding agent safe access to our production Postgres: strictly read-only, with a row limit and a query timeout, able to run EXPLAIN on slow queries, plus write the findings to a local markdown file in one folder only.

- mode: savant
- corpus: 1476 servers, 1099 with full README
- prompt tokens: 3523641 (estimated locally: 3,399,951)
- Savant time: 400.3s
- verification: **41/41 checks passed** (32 verified claims found only in READMEs; 0 tool collisions confirmed in 2+ servers)

## Summary
Two servers cover the whole task: S0037 for read-only Postgres (query, row cap, timeout, EXPLAIN), S0642 for the sandboxed markdown write. Checked together: their tool names do not overlap (all SQL tools are `pg_*`, the file tools are `read_file`/`list_dir`/`write_file`/`undo_last_write`), they share no env var, both speak stdio, and neither duplicates the other's job. Keep exactly one SQL connector and one file server; give S0642 a dedicated output folder, because it keeps its audit file there.

## Selected servers
### io.github.YawLabs/postgres-mcp
- covers: read-only Postgres query, row limit, query timeout, EXPLAIN, slow-query ranking
- tools: pg_query, pg_readonly, pg_explain, pg_top_queries, pg_health
- install: npm:@yawlabs/postgres-mcp (stdio)
- why: One stdio server (npx, one DATABASE_URL, no API key) that covers all four Postgres needs at once: engine-enforced read-only, explicit row and time bounds, a real EXPLAIN with hypothetical indexes, and the slow-query ranking that tells the agent what to EXPLAIN. It names production as the target and treats the DB role as the boundary, which matches your 'strictly read-only' requirement.
  > SQL runs in read-only transactions by default, and writes opt in via a single env var.
  > `pg_query` runs user SQL in a `BEGIN READ ONLY` transaction, so postgres itself blocks ordinary writes
  > large result sets are capped at `POSTGRES_MAX_ROWS` (default 1000) with a `truncated: true` flag
  > A result over `POSTGRES_MAX_RESULT_BYTES` (default 16 MiB) fails, and a statement that outlives `statement_timeout` is terminated at `POSTGRES_QUERY_DEADLINE_MS`.
  > `pg_explain` | `EXPLAIN` or `EXPLAIN ANALYZE` for a SQL statement.
  > `pg_top_queries` | Top N queries by total/mean execution time.
  > Connect with a least-privilege role: the role, not this server, is the security boundary.
  > GRANT pg_read_all_data TO mcp_reader;
### io.github.cardinelabs/fs-sandbox-mcp
- covers: write findings to one local folder
- tools: write_file, read_file, list_dir, undo_last_write
- install: npm:@cardinelabs/fs-sandbox-mcp (stdio) env: FS_SANDBOX_RW_DIR, FS_SANDBOX_RO_DIR, FS_SANDBOX_POLICY
- why: Its entire design is 'one folder, and nothing outside it': read-only vs read-write roots, dry-run writes, undo and an audit trail. That satisfies 'one folder only' structurally rather than by convention, and it is stdio, so it slots in next to the SQL server.
  > Filesystem MCP server with folder allow-list, tamper-evident audit log, dry-run writes and undo.
  > A small JSON file (or two environment variables) lists the root folders, each `ro` (read-only) or `rw` (read-write)
  > `write_file` | Writes a file in a `rw` root. `dryRun: true` shows what would happen without writing.
  > the audit log is written to `.fs-sandbox/audit.jsonl` inside the writable folder.

## Tool-name collisions
- `query` in io.github.Poudel0/postgres-mcp-safe: Keep only one SQL connector. Run a second one and the client sees `query` (or `run_query`) twice and can dispatch to the wrong server.
- `write_file` in io.github.modelcontextprotocol/server-filesystem: Keep only one file server. Two `write_file` implementations mean the agent may write through the wrong sandbox policy.

## Credentials you need
- `DATABASE_URL` (io.github.YawLabs/postgres-mcp): Point it at a least-privilege read-only role, not a superuser.
- `FS_SANDBOX_RW_DIR` (io.github.cardinelabs/fs-sandbox-mcp): The one folder the markdown findings may be written into; it also holds `.fs-sandbox/` audit state, so give it a dedicated folder.
- `POSTGRES_MAX_ROWS` (io.github.YawLabs/postgres-mcp) optional: Row cap; the default is already 1000.
- `POSTGRES_QUERY_DEADLINE_MS` (io.github.YawLabs/postgres-mcp) optional: Upper bound on a call; `statement_timeout` is what kills the query.
- `POSTGRES_MAX_RESULT_BYTES` (io.github.YawLabs/postgres-mcp) optional: Byte cap per result (default 16 MiB).
- `FS_SANDBOX_RO_DIR` (io.github.cardinelabs/fs-sandbox-mcp) optional: Optional read-only folder if you also want the agent to read existing notes.

## Runners-up rejected
- io.github.Poudel0/postgres-mcp-safe for read-only Postgres query with row and time caps: Equally safe and slightly smaller (4 tools, DB-enforced read-only), but it offers no slow-query ranking, so the agent cannot find what to EXPLAIN on its own; it also lacks an explicit byte/deadline budget beyond rows and seconds.
- io.github.alaev-dev/pg-doctor for EXPLAIN a query: Its `explain_statement` takes a `queryid` and plans only text PostgreSQL itself recorded in pg_stat_statements, and no tool accepts SQL at all, so it cannot run the ad-hoc SELECT you actually want to explain.
- io.github.gouranshul/pg-perf-mcp for find slow queries: Same slow-query-plus-EXPLAIN pair, but it needs several PGPERF_* values plus MCP_API_KEY, i.e. more credentials for the same answer.
- io.github.modelcontextprotocol/server-filesystem for write findings to one local folder: The official reference server is well maintained, but every allowed directory is writable unless you mark it, and it ships a large editing surface (edit, move, tree, search) for what is one file write.

## Gaps
- No single server in the corpus does both halves (read-only Postgres with limits and EXPLAIN, and a sandboxed local file write) well, so the minimum is a pair.
- Most Postgres connectors expose a generic `query`/`run_query` tool; I've assumed you want the dedicated `explain_query` method covered by a real explain tool, not by pasting EXPLAIN into a generic query.
