# Demo plan (60 to 90 s video, or 4 screenshots)

Use only footage and numbers from real runs. The measured outputs are in `examples/`.

1. **Hook (5 s).** Caption: "90,032 MCP servers. Which ones are really read-only?"
2. **Ask (10 s).** Run the Postgres task:
   `.venv/bin/python -m whichmcp pick "Give my coding agent safe access to our production Postgres: strictly read-only, with a row limit and a query timeout, able to run EXPLAIN on slow queries, plus write the findings to a local markdown file in one folder only."`
   Show the line `1476 servers, 1099 READMEs, ~3,399,951 tokens in ONE request`.
3. **Wait (cut).** Time to first token was about 6 minutes. Show `[savant] first token after …s`, then jump-cut with a caption like "3.52M tokens, one request".
4. **Answer (25 s).** Scroll `examples/postgres-1-full-3.5M/report.md`:
   - the two picks
   - the README quotes (`BEGIN READ ONLY`, `POSTGRES_MAX_ROWS`, `pg_top_queries`)
   - the rejected runner-up ("offers no slow-query ranking")
   - `41/41 checks passed (32 verified claims found only in READMEs)`
5. **Config (10 s).** `cat` its `mcp.json`. Only show it loading in Claude Code or OpenCode if that really works on camera.
6. **Control (15 s).** Side by side:
   - the descriptions-only baseline (no structured pick, 2 of 2 runs)
   - the 65-candidate control (a different pick)
7. **Close (5 s).** Repo URL + "Built with SubQ Savant".

**Screenshot fallback:**
- (a) the one-request line
- (b) the report top with the verification score
- (c) the picks and quotes
- (d) the rejected runner-up and the baseline result

**Tools:** QuickTime (Cmd+Shift+5), trimmed in iMovie or CapCut. Keep it under 2 min 20 s.

To record a fresh run rather than replay saved output, allow about 8 minutes per full call.
