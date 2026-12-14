# WhichMCP: Give my coding agent safe access to our production Postgres: strictly read-only, with a row limit and a query timeout, able to run EXPLAIN on slow queries, plus write the findings to a local markdown file in one folder only.

- mode: savant-top-65
- corpus: 65 servers, 56 with full README
- prompt tokens: 156154 (estimated locally: 149,963)
- Savant time: 103.9s
- verification: **22/23 checks passed** (16 verified claims found only in READMEs; 0 tool collisions confirmed in 2+ servers)

## Summary
Two servers, no overlap: S0007 (postgres-mcp-safe) for the strictly read-only Postgres side with --max-rows, --timeout and an explain tool, and S0017 (emperor-folder) to write the findings Markdown inside one folder. Checked together: tool names do not collide (S0007 exposes query, explain, list_tables, describe_table; S0017 exposes list, read, search, stat, write, edit, move), neither can replace the other, and the only conflicting requirement is operational - S0007 must be pointed at a non-superuser read-only role, while S0017 must be started with --writable plus a single --root or it will refuse the write.

## Selected servers
### io.github.Poudel0/postgres-mcp-safe
- covers: Run read-only SQL against a production Postgres, Cap rows returned per call, Cap wall time per call (query timeout), Run EXPLAIN (optionally ANALYZE) on a slow statement
- tools: query, explain
- install: npm:postgres-mcp-safe (stdio); oci:ghcr.io/poudel0/postgres-mcp-safe:0.1.3 (stdio)
- why: Strictly read-only is enforced by Postgres (fresh connection, READ ONLY transaction, one protocol-level statement) rather than by a SQL parser, and the repo ships a bypass suite with a canary table. Row cap and per-call timeout are first-class flags, and `explain` covers slow-query plans. Four tools, one required argument (the URL), stdio transport. Caveat: connect as a least-privileged role - the README warns that a superuser can defeat the transaction, and refuses superusers unless `--allow-superuser`.
  > A drop-in replacement for the deprecated `@modelcontextprotocol/server-postgres`, but actually read-only.
  > 1. Opens a **fresh connection** (no session state survives a call) and starts a `READ ONLY` transaction.
  > | `--max-rows` | `1000` | Rows returned per call. Extra rows are cut off with a note. |
  > | `--timeout` | `30s` | Time limit per call. |
  > | `explain` | `sql`, `analyze?` | Query plan. `analyze` needs `--allow-explain-analyze`. |
  > The [bypass suite](bypass_test.go) runs every known payload against a real database and checks a canary table after each one:
### io.github.yarenty/emperor-folder
- covers: Write findings as Markdown into exactly one local folder
- tools: write
- install: cargo:emperor-folder (stdio) env: FOLDER_WRITABLE
- why: The only file server that is confined to one root by construction (cap-std directory handle, no absolute-path open) and is read-only until the operator opts in. `write` with mode `create`/`overwrite`/`append` is exactly what saving a findings.md needs, and `--root` limits it to one folder. Runs over stdio with `serve --stdio`, which is what a coding agent spawns.
  > **An MCP server confined to one folder.**
  > emperor-folder serve --root ~/notes --writable # also write, edit and move
  > | `--root [NAME=]DIR` | (required) | A folder the server can see.
  > The server starts read-only:
  > Path and bytes written. Creates parent directories.
  > It does not check-then-open.

## Credentials you need
- `FOLDER_WRITABLE` (io.github.yarenty/emperor-folder) optional: optional; turns on the write/edit/move tools
- `DATABASE_URL` (io.github.Poudel0/postgres-mcp-safe): not an env var in this server's README: the Postgres connection string is a command-line argument, and the role it names is the real access control

## Runners-up rejected
- io.github.YawLabs/postgres-mcp for Read-only Postgres SQL + row limit + timeout + EXPLAIN: Broader DBA coverage (pg_top_queries, pg_index_advisor), but a much larger 20+ tool surface, several environment knobs (ALLOW_WRITES, POSTGRES_MAX_RESULT_BYTES, POSTGRES_QUERY_DEADLINE_MS) and its own long list of statements it must refuse; S0007 gets the same guarantees from Postgres itself with four tools and two flags.
- io.github.CloudCorpRecords/fileport for Write findings into one folder: Same sandbox shape and 14 file tools, but it offers write_file by default with no read-only default, and its confinement is a canonicalise-then-check on each path; S0017 opens the root once as a cap-std handle, which is the stronger answer to a path that changes between check and open.

## Gaps
- No server in the corpus combines production-Postgres access with general-purpose file writing: the Postgres servers have no file tools, and the file servers have no database tools. Two servers are needed, and the Markdown findings file is written by the agent through the file server.
- None of the Postgres servers ships a Markdown-report tool. The closest thing is S0041 (contextflo), which appends table notes to its own `.contextflo/context.md` via `add_table_context`; that is not a general findings file, so it is not counted as covering step 5.

## Failed checks
- quote · S0017 · It does not check-then-open.
