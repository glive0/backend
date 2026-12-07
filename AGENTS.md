# Repository graph workflow

Use the repository-wide Code Review Graph MCP server before broad exploration
of unfamiliar components. The single graph covers this monorepo; its local
database is not committed.

- Start with `get_architecture_overview_tool`, `semantic_search_nodes_tool`,
  or `query_graph_tool` to identify relevant files and relationships.
- Before changing a component, inspect its callers, importers, dependents, and
  tests with `query_graph_tool`; check cross-folder impact for infrastructure
  and deployment changes.
- For significant changes, use `get_impact_radius_tool` before editing and
  `detect_changes_tool` plus `get_review_context_tool` after implementation.
- Verify graph findings in source and tests. Infrastructure YAML paths do not
  establish runtime semantics; inspect Compose overlays and service configs.
- Check graph status and freshness. If stale, prefer an incremental update; do
  not rebuild the full graph unnecessarily. Report missing, partial, or stale
  coverage explicitly.
- Empty results are not proof that no dependency exists. Use ordinary source
  inspection and search when relationships are unresolved or files are
  unsupported.
- Keep credentials, local environment files, certificates, generated output,
  and graph data out of the index and Git.
