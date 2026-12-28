# BURO virtual user checks

Use the synthetic report to inspect example questions. Use a separate staging deployment for the real tool, network, model and database checks. A green synthetic run is insufficient for release approval.

## Offline test
From the project root in a fresh Python process with project dependencies installed, run

    python tools/prelive/prelive.py > synthetic.csv
    python tools/prelive/report_prelive.py synthetic.csv > synthetic.html
    python tools/prelive/smoke_prelive.py

The offline test creates a non-login user in memory, grants all four test tools and verifies tool eligibility. HR uses the optional catalog, the deterministic router, semantic compilation and rendering. Three base counts have a simulated handler. Other reports execute adapter SQL against per-question SQLite fixtures. Financial examples pair each question with predetermined arguments and sample rows. They test loan argument checks and presentation, savings intent and presentation, and activity response validation. They do not measure AI selection or query real financial systems. The smoke test simulates discovery and dispatch to verify rollback, coverage and read-only restrictions.

## Staging run
Use the same application revision, registered modules, active datasets and role names as the proposed release. Use isolated synthetic data, a separate cache, approved model endpoints and read-only upstream credentials. Disable outbound delivery. Never aim the runner at the live namespace or database. The namespace check is a guardrail and cannot check what databases a staging deployment points to. Fixture examples use 2025 dates and sample identifiers. Seed the appropriate test period and sample records. The staging runner takes the first available active branch and its zone for scoped examples.

From the directory containing run-staging.sh, set QA_CONTEXT and QA_NAMESPACE to the actual test values, then run bash run-staging.sh. Requires kubectl, Bash and Python 3 on the operator host. The script streams the runner into the existing Django container. No image rebuild or permanent administrator is needed. The runner uses one transaction for the disposable account, test audit records and grants. SQLite writers may block during the run. Session logs outside that database, model usage and upstream requests are not rolled back. Use a quiet disposable test copy.

The temporary identity has no password, staff or root flags. It receives all eligible reporting tools, ALL loan scope and configured HR policy groups. Real permissions at the server still apply. Disabled, approval-required, unregistered and delivery tools are excluded from automatic execution. MCP tools must explicitly declare readOnlyHint=true and not declare destructiveHint=true. The runner checks the expected tool before dispatch and rejects mismatched declared operations or tested arguments. General tools without an operation use the tool name as the topic. Missing examples are reported. Add two distinct questions per operation to the active semantic dataset and rerun. For single general examples, the runner also tries a polite variant.

## Decision
The private results folder contains JSON lines and a searchable HTML report including sample answers. Protect it like the source data. Exit 2 means coverage is incomplete. Investigate failures, missing declarations, empty results and unsupported operations. Any missing summary means the run was interrupted. A response only demonstrates that the expected tool returned a nonempty answer. Compare both answers per topic to independently approved reference figures and confirm cross-branch denials with restricted test users. Verify outbound and approval workflows separately in a sandbox. This command does not test browser sign-in or prove numeric correctness.
