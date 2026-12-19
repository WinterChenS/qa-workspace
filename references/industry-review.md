# QA Workspace v2.2 professional-process review

The methodology is aligned with the public ISTQB Certified Tester Foundation Level v4.0.1 syllabus, especially chapters 1 (activities and traceability), 4 (analysis/design), and 5 (planning/risk/monitoring/control/completion and defects). This is an independent implementation, not ISTQB certification or a claim of formal conformance with every industry-specific standard.

Official sources:
- https://istqb.org/certifications/certified-tester-foundation-level-ctfl-v4-0/
- https://istqb.org/wp-content/uploads/2024/11/ISTQB_CTFL_Syllabus_v4.0.1.pdf
- https://playwright.dev/docs/best-practices
- https://playwright.dev/docs/trace-viewer-intro

## Stage-to-implementation matrix

| Stage | Enforced implementation |
|---|---|
| Planning and scope | Structured objective, scope/out-of-scope, actual build, strategy, environment/test data, entry readiness, 1–5 impact/likelihood, traceable acceptance criteria. |
| Analysis and design | Every required AC must map to included cases. Unknown AC references and missing surface tags are rejected. Explicit positive, negative, boundary, state, permission, recovery and nonfunctional coverage decisions; covered dimensions link case IDs. Case-level techniques and actual coverage still need QA judgment. |
| Design review | review-plan validates entry readiness/coverage and records reviewer, notes, and case snapshot fingerprint. Missing coverage blocks execution; changed case selection or plan invalidates approval. Agent can review ordinary authorized test scope, not fabricate approval or accept risk on behalf of user. |
| Implementation | Stable case IDs/versioned snapshots, actual preconditions, steps/expectations, reusable test scripts and fixtures, script registration and independent replay. Verified artifact hash, dependency fingerprint, case version, build and environment. |
| Execution | Queued single job, status and attempt, screenshot/trace by step, actual vs expected and assertion status. Script first; changed mapped app dependencies can be retested with unchanged verified code, without model. Product failure not healed away. Native browser/API tools from the runtime. |
| Monitoring/control | Serve first, authenticated live SSE updates; Agent publishes progress before/during design and each action. Case status, queue, logs, defect triage, requirement coverage, batches, approvals, evidence preview, cancellation and interruption recovery. |
| Defect management | Repeated identical open failures deduplicated. Severity and category triage, reproduction/root cause notes, evidence and linked frozen case. Resolution requires triage plus passing retest. Waivers require explicit owner decision. |
| Completion | Exit gate checks plan readiness, all required criteria pass, all cases, deferred coverage, all defects resolved and current evidence integrity. Exceptions require explicit risk acceptance and report as residual risk; not clean release signoff. Per-batch HTML/MD/JSON reports generated automatically, along with current cycle reports. |

## Formal plan commands

Use the QA prefix from START.md (absolute paths and Python 3.10+):

1. Serve first and tell the user actual local URL. Write progress events using the CLI before long work.
2. Create cycle, analyze real requirements, generate cases and include IDs immediately in small batches so dashboard updates live.
3. Make a project plan JSON from assets/templates/plan.json (sample data only). Replace every sample criterion, build, risk, readiness, dimension and reason with the actual project observations. For entry checks, ready=true only when verified. The core design dimensions must be explicitly covered (link IDs), not_applicable (reason), or deferred (reason plus visible residual gap).
4. set-plan REQ-001 /path/to/plan.json
5. coverage REQ-001
6. review-plan REQ-001 --notes "Checked actual AC coverage, risk and environment; reviewed test steps and expected outcomes." The notes are a review record, not a certification. Program refuses unready/incomplete designs.
7. Queue or manually execute cases. After any scope change review again. A changed build or revised existing criterion after execution requires new cycle, preserving historical proof.
8. triage-defect REQ-001 1 --severity high --category product --notes "Reproduced twice on build X; expected/actual and impact..." Then retest to resolve. Categories product/automation/environment/requirements/unknown; severity critical/high/medium/low. Defect severity describes impact, separate from test priority.
9. Inspect coverage, batch and cycle reports; resolve exit issues. Close only after true ready or explicit owner-accepted residual risk. Missing screenshot or hash tampering cannot be a clean closure.
10. For older cycles created before v2.2, execution compatibility remains but clean closure requires a plan; set and review the missing plan. Closed regression copies approved design only when frozen case definitions are unchanged; if not, review new cycle before executing. Changed Git application dependencies can be tested via fast mode with unchanged reviewed scripts; changed script bytes/contract or environment must be independently reviewed first.

## Live progress contract

Serve before analysis, report its actual loopback URL immediately (local machine only). The user opens that page and does not need to enter cases. Use:

    QA progress --phase analysis --message "Parsing actual acceptance criteria"
    QA progress --cycle REQ-001 --phase design --message "Generating negative and boundary cases"
    QA progress --cycle REQ-001 --case TC-001 --step 2 --phase execution --message "Verifying subtotal assertion"

Call before each material action, not just after completion. Import and include finished groups of cases immediately. The manager writes progress on cycle creation/inclusion, plan/review, status, queue, Agent/runner dispatch, reporting and defect/closure. Local server pushes changes using authenticated SSE, reconnects and falls back to incremental polling on transport failure. Dashboard doesn't reload the document. Script executors may stream stdout lines such as:

    QA_PROGRESS {"step":2,"message":"Checking subtotal display"}

Flush output promptly. This is progress telemetry, not evidence; never claim step pass before real assertion. Standalone Agents receive instructions to use CLI progress. If a provider/harness cannot send intermediate events, show actual running state rather than fabricate tokens or step activity.

## Remaining boundaries

A skill cannot prove that a model is a qualified QA engineer or that a screenshot depicts genuine intended behavior. The code checks valid image bytes, timestamp, per-step evidence, recorded hashes and independent replay; inspect screenshots and actual test code, isolate data, avoid fixed sleeps/brittle snapshot refs, use user-facing locators and retryable assertions, and retain trace/network evidence when supported. A test suite's completeness depends on real requirements and risk review; 100% AC mapping is not exhaustive testing. Mandatory entry and exit rules are conservative defaults, not a claim of universal industry certification. Automated tests in this package exercise the manager, not real third-party apps; synthetic screenshot fixtures explicitly are not product evidence. Live Anvil embedded Pi and Ego CLI integration require acceptance on a machine with those runtimes, and visual WebView end-to-end should be run there. For sensitive/regulated projects, use their stricter standards and approvals.
