---
applyTo: '**'
description: >-
  Use the repository-wide Code Review Graph for focused exploration,
  dependency tracing, change-impact analysis, and review.
---

Follow the shared graph workflow in the root `AGENTS.md`. Use the
Code Review Graph MCP tools to narrow exploration, then verify relevant
relationships and behavior in source files and tests. Check whether results
are stale or incomplete; an empty result is not proof that no dependency
exists. For infrastructure changes, inspect Compose overlays and service
configuration directly because YAML path indexing does not prove runtime
semantics.
