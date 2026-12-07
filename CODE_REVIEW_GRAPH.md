# Code Review Graph

## Purpose and scope

This repository uses Code Review Graph (CRG) 2.4.0 as a local, incremental
structural index for the whole monorepo. It helps agents locate source,
relationships, tests, and change impact before reading the authoritative
files. It is not a substitute for source review or runtime validation.

The graph includes supported application and infrastructure sources,
Compose and deployment YAML, JSON, scripts, and architecture documentation.
CRG 2.4.0 indexes generic YAML/JSON structure without values; unsupported
formats may appear only as file nodes. Always inspect the original config to
understand runtime behavior. No embeddings or cloud services are enabled.

## Installation and version

CRG 2.4.0 is pinned because its schema and YAML/JSON support are required.
Install Python 3.10+ and `uv` (which provides `uvx`), then verify the pinned
launcher:

```powershell
uvx --from code-review-graph==2.4.0 code-review-graph --version
```

The MCP configurations use that same pinned launcher so agents do not open
the graph with incompatible versions. To upgrade, update the version in the
MCP configs and this document together, review the upstream upgrade notes,
then rebuild once if the new version requires a schema or parser migration.
Do not run an older CRG version against a graph opened by a newer version.

## Graph location, creation, and health

The database is stored at `.code-review-graph/graph.db` under the repository
root. It is shared by agents using this checkout, ignored by Git, and must
remain local. `.code-review-graphignore` supplements the tool's built-in and
Git ignore rules to exclude local environment values, credentials, keys,
certificates, logs, temporary files, and generated coverage/cache output.
The checked-in `.env.example` templates remain eligible for indexing.
The tracked `.code-review-graph/languages.toml` maps Markdown headings into
graph nodes so operational and architecture documentation can be discovered;
the Git ignore exception permits only this configuration file, not generated
graph data.

Build the graph once from the repository root:

```powershell
uvx --from code-review-graph==2.4.0 code-review-graph build --repo .
uvx --from code-review-graph==2.4.0 code-review-graph status --repo .
```

Use incremental updates for later changes:

```powershell
uvx --from code-review-graph==2.4.0 code-review-graph update --repo .
uvx --from code-review-graph==2.4.0 code-review-graph detect-changes --repo . --brief
```

`status` reports graph presence and counts; build/update report parse failures
and partial coverage. Rebuild only when the database is missing/corrupt or a
version migration requires it. Do not commit the database, caches, or
machine-specific paths.

## Agent integrations

### GitHub Copilot in VS Code

The root `.mcp.json` uses VS Code's current workspace-root MCP format. Enable
the VS Code `chat.mcp.workspaceRootConfig.enabled` setting if required by the
installed version, then reload the workspace and confirm that the
`code-review-graph` server and its tools are available. The CRG 2.4.0
Copilot installer writes the older `.vscode/mcp.json` Local-harness format;
this repository uses the current `.mcp.json` format instead.

### Codex

The official CRG installer adds the Codex skill, Git hooks, and MCP server.
On this machine it is configured with the pinned `uvx` command and no
repository-specific absolute working directory. To configure another Codex
installation:

```powershell
uvx --from code-review-graph==2.4.0 code-review-graph install --repo . --platform codex --no-instructions
codex mcp remove code-review-graph
codex mcp add code-review-graph -- uvx --from code-review-graph==2.4.0 code-review-graph serve
```

The installer adds incremental Git hooks for pre-commit, checkout, merge,
and rewrite events. Restart Codex after installing. Confirm the MCP entry
with `codex mcp get code-review-graph`; inspect hook state with
`code-review-graph hook-status`.

### Antigravity

Antigravity uses its global MCP configuration (`~/.gemini/antigravity/mcp_config.json`).
Configure it with the pinned `uvx` launcher or run:

```powershell
uvx --from code-review-graph==2.4.0 code-review-graph install --repo . --platform antigravity --no-instructions
```

If an older `code-review-graph` MCP server process (e.g., 2.3.9 / schema v13) is
already running in memory, restart the Antigravity MCP server so it loads
2.4.0 (schema v15).

### Other optional clients

Claude Code, Cursor, and Gemini CLI were not installed in this environment
and are not claimed as tested integrations. When available, configure them with
the official CRG installer (`code-review-graph install --repo . --platform <client>`).

## Normal agent workflow

See the root `AGENTS.md` for required graph-first exploration, dependency and
impact checks, source verification, and stale-graph handling. Prefer
`query_graph_tool`, `get_impact_radius_tool`, `detect_changes_tool`, and
`get_review_context_tool`. Use incremental updates rather than rebuilding
for ordinary changes.

## Recovery and troubleshooting

- If the graph is missing, build it once from the monorepo root.
- If status reports stale/partial data, review the warnings and run `update`;
  use a full build only for corruption or required schema/parser migration.
- If an MCP server is missing, check the selected agent's configuration and
  executable availability, then restart the agent.
- On Codex, check `codex mcp get code-review-graph` and
  `code-review-graph hook-status`. Git hooks may be declined by Codex until
  trusted.
- If a file or relationship is absent, confirm it is not ignored, check its
  file type is supported, and inspect it directly. Generic YAML/JSON graph
  nodes intentionally omit values.
- To recover from a corrupt database, stop graph users, move the local
  `.code-review-graph/` directory aside, then run `build` again. Never stage
  or commit that directory.

## Validation and local measurements

The initial build, indexed infrastructure paths, incremental update,
MCP protocol check, and database health/size are recorded in the task's
implementation report and CI checks. Measurements are specific to this
checkout and machine; they are not performance guarantees.
