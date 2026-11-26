# Planner invoice assignment

Inherit the parent instructions, including `rtk proxy` for shell commands.
The user authorized finishing the assignment, including planning, implementation,
Developer Edition deployment, fixture loading, and verification. The user also
requested a private GitHub repository in the account associated with
maxshirikalov@gmail.com. Let the user complete sign-in and authorization. Keep
payments simulated. Live vendor integration still needs vendor information.
The authorized repository is https://github.com/MaxShirikalov/planeco-project;
its remote delivery branch is `main`. The CLI account and requested verified
email were checked before repository creation.

## Resume efficiently

Read `docs/agent-handoff.md` and the active task in
`docs/implementation-state.json`. Read only its task section and verification
rows before opening relevant source. Update these checkpoints with real results.
Do not reprint whole fixtures or repeat passing checks without a changed concern.

## Project and environment

- Work from this folder, which contains `sfdx-project.json`.
- Use `planner-dev` explicitly for org commands. Verify its ID against
  `config/environment.json` before changes. No production deployments.
- Private GitHub publication of this assignment is explicitly authorized. Verify
  the intended account before creating the repository or pushing. Do not publish
  publicly or send external messages without a further user request.
- Use the installed official Salesforce skills when applicable. Check their
  examples against the pinned API and actual CLI help.
- Use Codex and the Salesforce CLI. Do not enable the retired Salesforce DX MCP
  package. Preserve the user's global Codex model and existing MCP settings.
- Never print access tokens, refresh tokens, CLI auth files, or session URLs.

## Build acceptance criteria for the next phase

- One invoice trigger with a separate handler and one shared rule service.
- Bulkify queries and DML; no SOQL or DML inside per-invoice loops.
- POST `/services/apexrest/planner-invoices` accepts the unchanged
  `{"source":"liquidity-tool","invoices":[...]}` envelope with 200 items and
  returns an ID or error for every input in original order.
- Preserve the six exact statuses listed in `config/decisions.json`.
- Canonical invoice identity: planner plus uppercased invoice number with all
  whitespace removed, preserving punctuation and leading zeros.
  Duplicate submissions remain audit rows with zero budget contribution;
  their canonical unique key is null.
- Match commissions by planner, project, and service. Resolve and document
  locking, partial-save retries, CRUD/FLS, and update/delete behavior.
- Keep assessment, approval, and payment states separate. No real payments.
- Keep PRJ-0412 PM routing on hold until its conflicting source values are
  resolved. Do not invent an approver or silently discard source rows.
- `config/decisions.json` contains proposed rules, not stakeholder sign-off.
- Use real assertions, including the supplied 200 records. Measure and report
  at least 85% Apex coverage; do not infer it from test names or local checks.
- Preserve `data/raw/` byte-for-byte; put derived files in `data/generated/`.
- Run `rtk proxy python3 scripts/check_setup.py` before claiming readiness.
