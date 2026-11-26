# Planeco planner invoice assignment

Implemented in Developer Edition `planner-dev` using API 68.0 and EUR. See the [repository landing page](../README.md) for submission documents and delivery context. Open **Planner Finance** from the Salesforce App Launcher. Original fixtures remain byte-for-byte intact in `data/raw/`.

## Deploy and run

Use Node 24, Salesforce CLI v2, Java 21 and Python 3.11. The prepared Mac has VS Code, Salesforce extensions, Code Analyzer and Codex. Run commands from this folder; `rtk` is the workspace convention.

```sh
rtk proxy npm ci
rtk proxy python3 scripts/check_setup.py --require-org
rtk proxy python3 scripts/sf_ops.py --name validate -- project deploy start --manifest manifest/package.xml --dry-run --test-level RunLocalTests --target-org planner-dev --wait 10
rtk proxy python3 scripts/sf_ops.py --name deploy -- project deploy start --manifest manifest/package.xml --test-level RunLocalTests --target-org planner-dev --wait 10
rtk proxy python3 scripts/sf_ops.py --name permissions -- org assign permset --name Planner_Finance --target-org planner-dev
rtk proxy python3 scripts/prepare_fixtures.py
rtk proxy python3 scripts/load_case.py --apply
rtk proxy npm run test:lwc -- -- --runInBand
```

`config/environment.json` pins the authorized org ID and type. For another org, authorize a distinct alias, configure EUR, and create a separate environment JSON with its verified ID. Guarded deployment and loading accept `--environment path`. Never copy this org's ID as another org's identity. Clean second-org installation has not been performed.

## Rules and API

One invoice trigger delegates to its handler and shared assessment service. It matches commissions by planner, project and service, locks planner accounts before reading exposure, and rebuilds maps on partial-save retries. Pending over-budget invoices reserve funds; signed credits reduce exposure. Equality to budget is allowed. Only canonical rows have unique identity keys. Duplicate submissions remain audit rows with zero contribution.

Identity is planner plus invoice number with whitespace removed and case ignored. Precedence is `DUPLICATE`, `NO_COMMISSION`, `PROJECT_CANCELLED_REVIEW`, `CREDIT_NOTE`, `NEEDS_PM_APPROVAL_OVER_BUDGET`, then `READY_FOR_APPROVAL`. All applicable reasons are retained. These are proposed business policies for discussion.

```sh
rtk proxy python3 scripts/sf_ops.py --name bulk-call -- api request rest /services/apexrest/planner-invoices --method POST --body @data/raw/bulk_payload_200.json --header Content-Type:application/json --target-org planner-dev
```

The original `source`/`invoices` envelope is accepted in one call. Each result has a 1-based `index` and committed `id` plus `status`, or an `error` with code, message and retryability. Batch HTTP codes: 200 for processed batches, 400 for malformed envelopes, 403 for unauthorized callers, 413 above 200 items. Future fixture dates are allowed. See [API contract](docs/api-contract.md).

Repeated submissions create duplicate audit rows and zero exposure. The history loader uses unique delivery keys and resumes without reinserting CSV rows. The HTTP verifier retains local receipts and verifies committed IDs before reusing a run.

## Verified behavior

Latest full Apex regression: **20 tests passed** after the manifest deployment and final test-class addition. Six Jest tests passed. Exact coverage, deployment ID, governor usage and static-analysis findings are in [verification evidence](evidence/implementation/). Real HTTP after history returned **26 ready, 159 over budget, 13 cancelled, 1 duplicate and 1 error**. Item 121 has the missing project. Replay added zero exposure. Concurrent HTTP proved one canonical identity and no lost contributions.

## Decisions and next steps

Private objects and Integration, PM and Finance permissions separate access. A PM mapping also needs explicit Project/Commission/Invoice record sharing; lookups do not inherit access. Visible master references use user mode; a narrow internal ledger reads hidden exposure. Financial inputs are immutable. Controlled rejection/Finance void releases reservations and retains identity. **Review Invoice** rechecks current ownership, project and budget. Approval and payment are separate; payment stays **Hold**. Reload the commission page after a review decision to refresh its budget display.

The demo uses a guarded Apex review action with actor/time/reason rather than native ApprovalProcess. Source PM names have no confirmed User mapping, so source projects remain held, especially PRJ-0412's Tessa/Jana conflict. Budget amendments, automatic invalidation after project changes, versioned decision history, native approvals and vendor payments are future work. There are no real payments or callouts.

See [five answers](docs/interview-answers.md), [plan](docs/implementation-plan.md), [verification matrix](docs/verification-matrix.md), and [demo](docs/demo-script.md). Static analysis has no critical/high findings; lower-severity documentation, complexity and Jest-adapter findings are recorded. Restricted roles were tested with actual Salesforce `System.runAs`; separate authenticated HTTP sessions were not provisioned. The log records observed work without claiming the case's four-hour minimum was independently verified.
