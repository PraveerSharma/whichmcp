# WhichMCP: When a Sentry error spikes, find the commit that caused it on GitHub, open a Linear ticket with the stack trace, and post a summary in Slack.

- mode: savant
- corpus: 2127 servers, 1252 with full README
- prompt tokens: 3526600 (estimated locally: 3,399,964)
- Savant time: 515.0s
- verification: **27/41 checks passed** (15 verified claims found only in READMEs; 0 tool collisions confirmed in 2+ servers)

## Summary
Smallest covering set: S0000 (Sentry) + S0200 (GitHub) + S0020 (Linear) + S0077 (Slack). Each step needs a different system, and no corpus server spans two of them; all four can run side by side (one Node/npm process, one GitHub process, one remote Linear endpoint, one Python/uvx Slack process).

## Selected servers
### io.github.getsentry/sentry-mcp
- covers: sentry_spike_and_stack_trace
- tools: search_issues / event detail tools (not named in its corpus README; see caveat)
- install: npm:@sentry/mcp-server (stdio) env: SENTRY_AUTH_TOKEN, SENTRY_HOST, SENTRY_URL; remote streamable-http: https://mcp.sentry.dev/mcp
- why: First-party server from Sentry, reachable as a remote HTTP endpoint or via npx, supports self-hosted instances, and documents its auth and limits.
  > Works with sentry.io and self-hosted Sentry.
  > Requires Node.js 22.15 or later.
  > install: npm:@sentry/mcp-server (stdio) env: SENTRY_AUTH_TOKEN, SENTRY_HOST, SENTRY_URL; remote streamable-http: https://mcp.sentry.dev/mcp
### io.github.github/github-mcp-server
- covers: github_commit_localisation
- tools: repos toolset (commits, file contents, code search), pull_requests
- install: oci:ghcr.io/github/github-mcp-server:2.3.0 (stdio); remote streamable-http: https://api.githubcopilot.com/mcp/
- why: Official server; toolsets can be trimmed to repos + pull_requests, it works against GitHub directly (Docker, Go build, or remote https://api.githubcopilot.com/mcp/), and it covers commit history, file contents and code search, which is what locating the offending commit needs.
  > The GitHub MCP Server connects AI tools directly to GitHub's platform.
  > github-mcp-server --tools get_file_contents,issue_read,create_pull_request
### app.linear/linear
- covers: linear_issue_creation
- tools: issues, projects, documents (per description)
- install: remote streamable-http: https://mcp.linear.app/mcp; remote streamable-http: https://mcp.linear.app/mcp/readonly
- why: First-party Linear server, remote over HTTP with the client's sign-in, nothing to install or store; a read-only variant is published at the same host.
  > Find and manage issues, projects, and documents in your Linear workspace.
  > remote streamable-http: https://mcp.linear.app/mcp; remote streamable-http: https://mcp.linear.app/mcp/readonly
### io.github.qungtai/slack-mcp
- covers: slack_summary_post
- tools: slack_send_message, slack_read_channel, slack_search_messages
- install: pypi:slack-user-mcp (stdio) env: SLACK_MCP_TOKEN, SLACK_MCP_WRITE_CHANNELS, SLACK_MCP_READ_CHANNELS, SLACK_MCP_READ_ONLY, SLACK_MCP_ALLOW_DMS, SLACK_MCP_ALLOW_CREATE, SLACK_MCP_NO_TRACE, SLACK_MCP_TOOLSETS, SLACK_MCP_DOWNLOAD_DIR, SLACK_MCP_HOSTED, SLACK_MCP_TRANSPORT, SLACK_MCP_HOST, SLACK_MCP_PORT, SLACK_MCP_CACHE_TTL, SLACK_MCP_TOKEN_STORE, SLACK_MCP_CREDENTIALS_FILE, SLACK_MCP_KEYCHAIN_SERVICE, SLACK_MCP_LOCK_PATH, SLACK_MCP_CLIENT_ID, SLACK_MCP_CLIENT_SECRET, SLACK_MCP_PROFILE, SLACK_MCP_BOT_TOKEN, SLACK_MCP_APP_TOKEN, SLACK_MCP_ENTERPRISE_TOKEN, SLACK_MCP_ENABLE_BOT, SLACK_MCP_ENABLE_ENTERPRISE, SLACK_MCP_ALLOW_ENTERPRISE_WRITES, SLACK_MCP_ALLOW_PUBLIC_LINKS, SLACK_MCP_CONFIGURATION_TOKEN, SLACK_MCP_SESSION_TOKEN, SLACK_MCP_SESSION_COOKIE; mcpb:https://github.com/qungtai/slack-mcp/releases/download/v0.2.0/slack-user-mcp-0.2.0.mcpb (stdio)
- why: Local stdio, most complete documented Slack surface, trimmable to the messages toolset, safety guard on writes, OAuth login or an existing user token.
  > 84 tools in 14 toolsets, all implemented locally against the Slack Web API. Nothing needs Slack's hosted MCP server.
  > SLACK_MCP_TOOLSETS=messages,reading,search exposes only those toolsets
  > Your workspace may require an admin to approve the app.

## Tool-name collisions
- `issue_read / get_issue family (only names documented in the corpus: S0200 `issue_read`; S0096 and S0064 `get_issue`)` in io.github.getsentry/sentry-mcp, io.github.github/github-mcp-server, app.linear/linear, io.github.qungtai/slack-mcp: Namespacing the four tools by server (mcp__sentry__, mcp__github__, mcp__linear__, mcp__slack__) is required; the corpus documents no exact clash between the four chosen servers, but the runner-ups do clash.

## Credentials you need
- `SENTRY_AUTH_TOKEN` (io.github.getsentry/sentry-mcp)
- `SENTRY_HOST / SENTRY_URL (optional, self-hosted)` (io.github.getsentry/sentry-mcp)
- `GITHUB_PERSONAL_ACCESS_TOKEN` (io.github.github/github-mcp-server)
- `GITHUB_TOOLSETS (optional: trim the tool surface)` (io.github.github/github-mcp-server)
- `SLACK_MCP_TOKEN (optional: xoxp user token instead of OAuth login)` (io.github.qungtai/slack-mcp)
- `SLACK_MCP_WRITE_CHANNELS (recommended: channels the agent may post in)` (io.github.qungtai/slack-mcp)

## Runners-up rejected
- io.github.CloudCorpRecords/errorwatch for sentry_spike_and_stack_trace: Its README enumerates the Sentry tools, including event/stack-trace reads, but it is a third-party rebuild and says of itself: "This is a core subset of the Sentry API, not the whole surface:"
- io.github.cyanheads/git-mcp-server for github_commit_localisation: It has the sharpest line-level tool ("Line-level authorship with deduplicated commit metadata") but needs a local checkout (`GIT_BASE_DIR`) and cannot search code, issues or PRs on GitHub.
- io.github.adelaidasofia/linear-mcp for linear_issue_creation: The richest community Linear server (57 tools, multi-workspace) but it needs a personal API key: `install: pypi:adelaidasofia-linear-mcp (stdio) env: LINEAR_PAT`
- io.github.mindstone/mcp-server-slack for slack_summary_post: 39 tools and OAuth, but the host must run the OAuth flow and write token files: "This server is designed for host-orchestrated OAuth: the host writes per-workspace token files to disk and the server reads them."

## Failed checks
- tool named in README · S0000 · search_issues / event detail tools (not named in its corpus README; see caveat)
- tool named in README · S0200 · repos toolset (commits, file contents, code search)
- tool named in README · S0020 · issues, projects, documents (per description)
- quote · S0077 · SLACK_MCP_TOOLSETS=messages,reading,search exposes only those toolsets
- tool named in README · S0077 · slack_search_messages
- env var named · S0000 · SENTRY_HOST / SENTRY_URL (optional, self-hosted)
- env var named · S0200 · GITHUB_TOOLSETS (optional: trim the tool surface)
- env var named · S0077 · SLACK_MCP_TOKEN (optional: xoxp user token instead of OAuth login)
- env quote · S0077 · If you already have a user token (xoxp-...), skip the login and set SLACK_MCP_TOKEN in the client config instead.
- env var named · S0077 · SLACK_MCP_WRITE_CHANNELS (recommended: channels the agent may post in)
- collision tool named · S0000 · issue_read / get_issue family (only names documented in the corpus: S0200 `issue_read`; S0096 and S0064 `get_issue`)
- collision tool named · S0200 · issue_read / get_issue family (only names documented in the corpus: S0200 `issue_read`; S0096 and S0064 `get_issue`)
- collision tool named · S0020 · issue_read / get_issue family (only names documented in the corpus: S0200 `issue_read`; S0096 and S0064 `get_issue`)
- collision tool named · S0077 · issue_read / get_issue family (only names documented in the corpus: S0200 `issue_read`; S0096 and S0064 `get_issue`)
