# Project, requirement, revision and Agent session isolation (v2.3)

## Model

Project is a local checkout/workspace root. Its stable UUID is in .qa/project.json, SQLite and scripts stay in that project's .qa. The local user registry in ~/.qa-workspace/registry.sqlite3 (override QA_REGISTRY_DIR) contains project IDs, paths, dashboard URLs and session bindings only. It never consolidates project test results or credentials. A registered project can be renamed or moved if the old location is absent. Copying a live project produces a duplicate UUID; init refuses registration if the original still exists. A deliberate owner-confirmed clone can use project-rekey --confirm-duplicate-clone; existing local test files remain cloned (not silently erased) and cloned session mappings are removed. For a clean unrelated project initialize a fresh .qa, do not clone its historical test data.

Automatic root resolution uses explicit --project, host QA_PROJECT_ROOT, nearest initialized project boundary within the nearest Git repo, Git top-level, then known project markers. Ambiguous directory fails and asks for actual root. For deliberately isolated monorepo subprojects/worktrees use explicit --project once. A project ID is local to a checkout, not a hash of a remote URL or display name; two different checkouts/forks are not silently merged.

A requirement is a stable project entity with revisions. Each new test cycle snapshots a specific revision and its cases. Revised requirements preserve prior cycles/test evidence and must relink/review affected cases before new execution. A closed cycle's regression creates a new cycle, inheriting reviewed plan only when requirement revision and case design are unchanged. The project case/script library is intentionally reusable across requirements; links include requirement revision and namespaced AC (REQ-001/AC-01). Linking a canonical shared case does not bump its version just because another AC refers to it. Execution results, plans, defects, screenshots, report files and jobs remain in their original cycle. Scope means logical application isolation and separate project DBs, not an operating system security sandbox.

## Invocation (preferred scoped mode)

The CLI supports --project (optional when discoverable), --session and --requirement-id as global options BEFORE subcommands. Host may provide QA_PROJECT_ROOT, QA_AGENT_SESSION_ID and QA_REQUIREMENT_ID. Prefer the real host's stable qualified session ID, e.g. anvil:<actual-session-id>; Pi or another host must expose it legitimately through runtime. Do not search private session stores to guess IDs. If host cannot expose its ID, invoke bind-session without --id to generate a unique QA session ID, capture it in current conversation context, and pass --session on every subsequent operation. Do not reuse a generated session ID for unrelated conversations. This is a portable fallback, not automatic identification of a host conversation.

Start workflow:
1. Discover project from actual workdir or host; run init. Project UUID is returned.
2. Check existing binding (session-info if bound). For new feature, create requirement with actual user-supplied requirement text as Markdown. This does not require waiting for full QA analysis. Bind once. If already bound and asked to switch to another requirement, ask user to start a new Agent conversation or use newly identified host session; never rebind silently.
3. Start serve in the bound session **before lengthy work**, send exact local URL immediately; server token is scoped to this requirement. Publish progress during every material QA stage. If dashboard is stopped, restart with same session; the database persists.
4. Create cycle with requirement ID automatically inherited from the binding; choose a unique cycle ID. Design cases and import them through scoped command. Include linked IDs, produce plan and review; initial criteria can be written AC-01 and the CLI qualifies them with current REQ ID automatically. If a case is reused, explicitly link it against this revision's actual AC, then include it. Case definitions are shared; never update another requirement's historical snapshot just to make the current plan pass.
5. Execute and report as before. Queued Agent children receive project and requirement IDs, and a child session binding in QA_AGENT_SESSION_ID; when available the parent session ID is persisted with the job. The Agent adapter receives frozen cycle and case, not data from unrelated requirements. A custom host bridge should preserve its actual host session and require per-job scope before calling browser tools.
6. For changed specs use requirement-revise within same bound conversation. Do not overwrite historical revision. New revision starts with no new links automatically: explicitly associate reviewed compatible assets or create new cases. Start a new cycle.

Example commands (QA = python3 "<skill>/scripts/qa.py" --project "<project>"; Windows py -3):
- QA init
- QA requirement-add REQ-LOGIN --title "Login" --file /path/to/user-requirement.md --source "ticket or PR" 
- QA bind-session REQ-LOGIN --id "anvil:ACTUAL-SESSION-ID"
- QA --session "anvil:ACTUAL-SESSION-ID" serve --port 0
- QA --session "anvil:ACTUAL-SESSION-ID" progress --phase analysis --message "Analyzing login criteria"
- QA --session "anvil:ACTUAL-SESSION-ID" create LOGIN-CYCLE-001 --title "First QA" --target http://127.0.0.1:3000 --environment local
- QA --session "anvil:ACTUAL-SESSION-ID" import-cases /path/to/cases.json
- QA --session "anvil:ACTUAL-SESSION-ID" include LOGIN-CYCLE-001 TC-LOGIN-001
- QA --session "anvil:ACTUAL-SESSION-ID" link-case TC-EXISTING --criteria AC-02 (explicit reuse)
- QA --session "anvil:ACTUAL-SESSION-ID" set-plan LOGIN-CYCLE-001 /path/to/plan.json
- QA --session "anvil:ACTUAL-SESSION-ID" review-plan LOGIN-CYCLE-001 --notes "Real plan reviewed; entry conditions verified"
- QA --session "anvil:ACTUAL-SESSION-ID" cycles / live / view / queue / report (use normal arguments from references)
- QA --session "anvil:ACTUAL-SESSION-ID" requirement-revise REQ-LOGIN --title "Login revision" --file /path/to/revised.md

Bound CLI rejects cross-project/requirement commands. Project-wide configuration is an unscoped administrative command, not something a test child should silently change. The owner may intentionally launch unscoped project dashboard for project-level overview; it can select requirements explicitly, and per-selection queries include requirement ID. A scoped dashboard cannot request another requirement's run detail, log, report, screenshot or progress using guessed IDs. Shared project asset definitions are intentionally project-wide through CLI so they can be reused; link before a scoped test can include/register them. Live SSE emits only a change notification; the page then requests scoped data. No need to refresh manually.

Multi-project home: run python3 "<skill>/scripts/qa.py" hub --port 0 in an unscoped owner terminal. The local authenticated page lists registered projects and opens verified project-specific dashboards. If absent, a deliberate click launches that registered project's local server, not arbitrary shell commands. Each project dashboard has a project selector and requirement selector (locked when session-scoped). Dashboard servers and hub bind only 127.0.0.1. User can stop the service process; test jobs/DB survive restart; explicit recovery applies after a crash. Do not expose the registry or dashboards across a network without proper independent authorization/authentication.

Compatibility: v2.2 cycles migrate as individual legacy requirements and their old unqualified ACs are preserved. For new requirements use strict modern workflow. Old .qa DB must be retained on upgrade; CLI init performs safe schema migration. Portable case/asset exports alone cannot restore requirement/session links, run evidence or cycle history: for full backup stop all writers and copy the entire project .qa directory (including project ID, database, scripts and evidence). Use private backups; avoid committing session IDs, DB, screenshots or private test fixtures.

Reference methodology: TestRail project types https://support.testrail.com/hc/en-us/articles/7076923860244-Projects-and-their-types ; Qase concepts https://docs.qase.io/en/articles/14442829-qase-concepts ; Kiwi TCMS https://kiwitcms.readthedocs.io/en/stable/guide/introduction.html ; Pi sessions https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/sessions.md .
