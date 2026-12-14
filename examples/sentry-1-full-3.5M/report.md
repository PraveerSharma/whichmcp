# WhichMCP: When a Sentry error spikes, find the commit that caused it on GitHub, open a Linear ticket with the stack trace, and post a summary in Slack.

- mode: savant
- corpus: 2127 servers, 1252 with full README
- prompt tokens: 3526675 (estimated locally: 3,399,964)
- Savant time: 331.9s
- verification: **25/30 checks passed** (7 verified claims found only in READMEs; 0 tool collisions confirmed in 2+ servers)

## Summary
Four servers, one per service: Sentry (S0000), GitHub (S0200), Linear (S0020) and Slack (S0120). No single server in the corpus covers Sentry, GitHub, Linear and Slack together, so four is the smallest set. Three of the four READMEs don't list tool names, so exact tool ids and any name collisions must be checked with tools/list after connecting.

## Selected servers
### io.github.getsentry/sentry-mcp
- covers: Detect the spike and read the stack trace
- tools: 
- install: npm:@sentry/mcp-server (stdio) env: SENTRY_AUTH_TOKEN, SENTRY_HOST, SENTRY_URL; remote streamable-http: https://mcp.sentry.dev/mcp
- why: The official Sentry server, with a hosted remote endpoint and a stdio package. Its README does not enumerate tool names, so the exact ids (issue search, event/stack-trace read) must be read from tools/list. Sentry's own server is the one that stays in step with the API.
  > MCP server for Sentry - error monitoring, issue tracking, and debugging for AI assistants
  > remote streamable-http: https://mcp.sentry.dev/mcp
### io.github.github/github-mcp-server
- covers: Find and read the commit
- tools: 
- install: oci:ghcr.io/github/github-mcp-server:2.3.0 (stdio); remote streamable-http: https://api.githubcopilot.com/mcp/
- why: GitHub's own server, with a remote endpoint and a Docker stdio image, covering repos, commits, PRs and code search. The README lists its toolsets rather than every tool id, so confirm the commit tools with tools/list.
  > Repository Management: Browse and query code, search files, analyze commits, and understand project structure across any repository you have access to.
### app.linear/linear
- covers: Open the ticket
- tools: 
- install: remote streamable-http: https://mcp.linear.app/mcp; remote streamable-http: https://mcp.linear.app/mcp/readonly
- why: The official Linear server: remote, OAuth, nothing to install. Only its install block is in the corpus, so tool ids come from tools/list.
  > Find and manage issues, projects, and documents in your Linear workspace.
  > remote streamable-http: https://mcp.linear.app/mcp
### com.pulsemcp/slack
- covers: Post the summary
- tools: slack_post_message
- install: npm:slack-workspace-mcp-server (stdio) env: SLACK_BOT_TOKEN, ENABLED_TOOLGROUPS
- why: The only Slack option whose README documents a plain post tool, with a bot token and no browser session. There is no official Slack server in the corpus.
  > MCP server for Slack — read/write messages, manage threads, and react to messages.
  > Post a new message to a channel

## Tool-name collisions
- `search_issues / get_issue` in io.github.getsentry/sentry-mcp, io.github.github/github-mcp-server, com.pulsemcp/slack: Keep them apart: nothing is shared. Register each server under its own name (sentry, github, linear, slack) and never flatten them into one tool namespace. Only the Slack surface is enumerated in its README, and every one of its tools is prefixed slack_.
- `slack_post_message / slack_get_channel_history` in com.pulsemcp/slack: Not in this set: only one Slack server is used. It is a reason not to add a second one (e.g. two servers from one family) just for one extra tool.

## Credentials you need
- `SENTRY_AUTH_TOKEN` (io.github.getsentry/sentry-mcp) optional: Optional for the hosted endpoint; the CLI login can be used instead.
- `SENTRY_HOST` (io.github.getsentry/sentry-mcp) optional: Self-hosted Sentry only.
- `SENTRY_URL` (io.github.getsentry/sentry-mcp) optional: Self-hosted Sentry only.
- `GITHUB_PERSONAL_ACCESS_TOKEN` (io.github.github/github-mcp-server) optional: Only if you do not use the OAuth login; the token takes precedence over OAuth.
- `SLACK_BOT_TOKEN` (com.pulsemcp/slack): Bot token from your Slack app; the write tools need the chat:write scope.

## Runners-up rejected
- io.github.CloudCorpRecords/errorwatch for read the Sentry event and its stack trace: A community rebuild: its README does document the event read, but it has neither Sentry's own maintenance nor the hosted endpoint, and its surface is a subset.
- io.github.pipeworx-io/github for find the causing commit on GitHub: Documented list_commits with since/until filters, but it is a gateway pack that injects ~30 meta-tools and needs a Pipeworx key for account tools.
- io.usefulapi/linear for open the Linear ticket: OAuth sign-in and a documented create tool, but it is a metered hosted server with a 50-call free tier.
- io.github.pipeworx-io/slack_connect for post the Slack summary: A simple hosted send that auto-joins the channel, but it is a Pipeworx gateway pack (key needed for real Slack data).

## Gaps
- No single server in the corpus spans Sentry, GitHub, Linear and Slack, so four servers is the floor for this task.
- Three of the four READMEs do not enumerate their tool names, so coverage and collisions can only be confirmed by calling tools/list after connecting.

## Failed checks
- env quote · S0120 · The two write tools need the `chat:write` scope in token mode.
- collision tool named · S0000 · search_issues / get_issue
- collision tool named · S0200 · search_issues / get_issue
- collision tool named · S0120 · search_issues / get_issue
- collision tool named · S0120 · slack_post_message / slack_get_channel_history
