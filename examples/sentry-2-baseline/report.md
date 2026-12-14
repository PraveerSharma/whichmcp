# WhichMCP: When a Sentry error spikes, find the commit that caused it on GitHub, open a Linear ticket with the stack trace, and post a summary in Slack.

- mode: savant-baseline
- corpus: 2127 servers, 0 with full README
- prompt tokens: 196368 (estimated locally: 186,097)
- Savant time: 84.4s
- verification: **26/26 checks passed** (0 verified claims found only in READMEs; 0 tool collisions confirmed in 2+ servers)

## Summary
Four servers, one per step: S0000 (Sentry) -> S0200 (GitHub) -> S0020 (Linear) -> S0120 (Slack). No single corpus server spans all four, and no tool-name collisions can be confirmed because not one entry ships a README with tool names - all are stubs carrying only a title, description and install metadata. The one real overlap is the SENTRY_AUTH_TOKEN credential name, shared by S0000, S0004, S0032, S0011 and S1329; if you ever switch Sentry servers the same token keeps working, but the surrounding env names do not. Transport is compatible: three servers run stdio or hosted HTTP alongside a single Slack stdio server, so a client that supports both transports can host the whole set. The weakest link is step 2: the stack trace is plain text, so commit identification depends on the agent's own code-search reasoning over GitHub, and if the error is a browser-side minified trace you would additionally need a source-map server such as S0069 (io.github.MasonChow/source-map-parser-mcp).

## Selected servers
### io.github.getsentry/sentry-mcp
- covers: Read Sentry issues/events and their stack traces
- tools: 
- install: npm:@sentry/mcp-server (stdio) env: SENTRY_AUTH_TOKEN, SENTRY_HOST, SENTRY_URL; remote streamable-http: https://mcp.sentry.dev/mcp
- why: The only Sentry server published by Sentry itself (getsentry), and the only one offering both a local stdio install and a hosted streamable-http endpoint, so it fits either deployment. Its tools are empty because the corpus has no README for it - the description is all that is documented.
  > MCP server for Sentry - error monitoring, issue tracking, and debugging for AI assistants
  > install: npm:@sentry/mcp-server (stdio) env: SENTRY_AUTH_TOKEN, SENTRY_HOST, SENTRY_URL; remote streamable-http: https://mcp.sentry.dev/mcp
### io.github.github/github-mcp-server
- covers: Locate the commit behind the error on GitHub
- tools: 
- install: oci:ghcr.io/github/github-mcp-server:2.3.0 (stdio); remote streamable-http: https://api.githubcopilot.com/mcp/
- why: Official GitHub server, available both as a self-hosted container and as a hosted endpoint, which keeps the auth burden lowest. Tools are empty: no README in the corpus names any.
  > Connect AI assistants to GitHub - manage repos, issues, PRs, and workflows through natural language.
  > install: oci:ghcr.io/github/github-mcp-server:2.3.0 (stdio); remote streamable-http: https://api.githubcopilot.com/mcp/
### app.linear/linear
- covers: Open a Linear issue containing the stack trace
- tools: 
- install: remote streamable-http: https://mcp.linear.app/mcp; remote streamable-http: https://mcp.linear.app/mcp/readonly
- why: Official Linear hosted server with a read-only variant; OAuth means no API key to paste. Tools are empty because the corpus has no README for it.
  > Find and manage issues, projects, and documents in your Linear workspace.
  > install: remote streamable-http: https://mcp.linear.app/mcp; remote streamable-http: https://mcp.linear.app/mcp/readonly
### com.pulsemcp/slack
- covers: Post the summary into Slack
- tools: 
- install: npm:slack-workspace-mcp-server (stdio) env: SLACK_BOT_TOKEN, ENABLED_TOOLGROUPS
- why: Explicitly read/write (it can post, unlike the read-only Slack servers) and it gates tools by toolgroup, which keeps the context small. Tools are empty: no README is present in the corpus.
  > MCP server for Slack — read/write messages, manage threads, and react to messages.
  > install: npm:slack-workspace-mcp-server (stdio) env: SLACK_BOT_TOKEN, ENABLED_TOOLGROUPS

## Credentials you need
- `SENTRY_AUTH_TOKEN` (io.github.getsentry/sentry-mcp): required by S0000 (also named by S0004, S0032, S0011, S1329)
- `SENTRY_HOST` (io.github.getsentry/sentry-mcp) optional: only if you self-host Sentry
- `SENTRY_URL` (io.github.getsentry/sentry-mcp) optional: only if you self-host Sentry
- `SLACK_BOT_TOKEN` (com.pulsemcp/slack): bot token needed to post the summary
- `ENABLED_TOOLGROUPS` (com.pulsemcp/slack) optional: optional tool allow-list, not a credential

## Runners-up rejected
- io.usefulapi/sentry for Sentry error + stack trace: Its entry documents concrete Sentry tools, but it is remote-only with no documented env var or local install, and nothing in the corpus shows maintenance; the vendor's own server also offers a stdio npm install with an explicit token.
- io.github.sumirati/mcp-github for GitHub commit lookup: Unofficial and needs a PAT; the official server offers a hosted OAuth endpoint as well as a container, and is the upstream project.
- io.github.adelaidasofia/linear-mcp for Linear ticket creation: More tools claimed (57), but requires LINEAR_PAT and is a single-maintainer PyPI package; the official hosted Linear server needs no token handling in the agent.
- io.github.mrfentmen/slack-mcp for Slack summary post: Simple bot-token Slack wrapper with post capability, but it lists no env vars and no toolgroups, while S0120 documents both an env surface and toolgroup gating.

## Gaps
- No server in the corpus links a Sentry stack trace to a specific commit: S0000 only reads Sentry, S0200 only reads GitHub, so the agent must chain them itself.
- No server exposes documented tool names at all - every entry in the corpus is a stub with title/description/install only, so tool-level wiring cannot be verified.
- Linear (S0020) and GitHub (S0200) require OAuth sign-in against their hosted endpoints; the corpus lists no env var for either, so those credentials are not quotable from a README.
