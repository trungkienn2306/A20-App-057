---
name: project-docs-maintenance
description: "Invoke this skill after any work session that changes code or code-adjacent configuration to keep docs/project documentation up to date."
---

# Project Documentation Maintenance

Use this skill before completing any work session that changed source code, tests, migrations, infrastructure configuration, environment examples, API contracts, AI-worker behavior, or user-facing behavior.

## Goal

Keep the project documentation in `docs/project/` accurate with the current implementation. Documentation should describe the system as it is now, not the plan, the previous behavior, or the implementation journey.

## Scope

Review and update documentation under:

- `docs/project/en/`
- Any other language-specific or project-level documentation directories under `docs/project/`

Primary English documentation files include:

- `docs/project/en/prd.md`
- `docs/project/en/api_documentation.md`
- `docs/project/en/architecture_documentation.md`
- `docs/project/en/database_schema.md`
- `docs/project/en/student_agent.md`
- `docs/project/en/admin_agent.md`
- `docs/project/en/rag.md`

## When to Run

Run this skill when the session includes any of these changes:

- New or changed backend endpoints, schemas, services, jobs, permissions, or business rules
- New or changed frontend routes, workflows, forms, roles, or visible behavior
- New or changed database models, migrations, relationships, indexes, or seed assumptions
- New or changed RAG, AI-worker, retrieval, prompt, model, vector, graph, or ingestion behavior
- New or changed environment variables, Docker services, setup commands, or deployment assumptions
- Test changes that document behavior not already captured in project docs

Do not run this skill for documentation-only edits that already fully update `docs/project/`, pure formatting, dependency lockfile churn with no behavior change, or exploratory work with no repository changes.

## Workflow

1. Inspect the actual changed files and diffs.
2. Identify which project docs describe the changed behavior.
3. Read the relevant docs before editing them.
4. Update only the sections that are stale or incomplete.
5. Keep documentation concise, factual, and implementation-aligned.
6. Remove or correct obsolete claims instead of appending contradictory notes.
7. If no documentation update is needed, state that the docs were checked and why no change was required.

## Documentation Standards

- Write documentation in English unless updating an existing non-English document.
- Prefer stable product and architecture facts over commit/session narratives.
- Do not mention Claude, the current session, temporary implementation details, or internal TODOs unless the document already tracks them.
- Do not manually update prompt logs or `.ai-log` files.
- Preserve existing headings, tables, and terminology where practical.
- Use paths and names that exist in the current repository.
- Verify file paths, environment variable names, endpoint names, and role names against the code before documenting them.

## Suggested Review Map

| Change area | Documentation to check |
|---|---|
| Backend API routes, schemas, auth, services | `api_documentation.md`, `architecture_documentation.md`, role-specific docs |
| Database models or migrations | `database_schema.md`, `architecture_documentation.md` |
| Frontend user workflows | `prd.md`, `student_agent.md`, `admin_agent.md`, `api_documentation.md` if API usage changed |
| RAG or AI worker behavior | `rag.md`, `architecture_documentation.md`, environment variable docs |
| Environment or setup changes | `architecture_documentation.md`, `rag.md`, root guidance files if relevant |
| Role permissions or workflows | `student_agent.md`, `admin_agent.md`, `prd.md`, `api_documentation.md` |

## Completion Checklist

Before ending the session, confirm:

- Relevant docs in `docs/project/` were reviewed.
- Any stale documentation was updated.
- New behavior is documented at the product, API, architecture, database, or agent level as appropriate.
- Documentation does not contradict the current code.
- If no doc edits were needed, the final response says so briefly.
