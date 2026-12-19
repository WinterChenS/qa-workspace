# Lifecycle and command reference

## Local dependency and launch

Python 3.10+ standard library; SQLite comes with Python. No package install, API key or internet access needed for the management layer. An AI model/Anvil is needed to design and perform tests. This package does not itself implement an LLM or browser driver.

All examples use a shorthand: `QA` means the command `python3 "<skill>/scripts/qa.py" --project "<project>"` (Windows: `py -3`). Substitute the actual command. Optional global `--actor` before the command records the named actor. Dashboard actions use `dashboard`.

## Commands

| Suffix after QA | Operation |
|---|---|
| `init` | Initialize idempotently, create scripts/fixtures/cycles and local database. |
| `cases` | Read case library with versions. |
| `import-cases path/to/cases.json` | Insert/update case definitions by stable ID; validation is atomic. |
| `export-cases` | Write portable `.qa/cases.json`. |
| `create REQ-001 --title "Checkout" --requirement-file requirement.md --target http://localhost:3000 --environment local` | Start cycle. Requirements are persisted in its record; pick a unique ID. |
| `include REQ-001 TC-CART-001 TC-CART-002` | Snapshot selected library cases into cycle; repeated include is harmless. |
| `serve --port 8765` | Host interactive dashboard on 127.0.0.1 only. Ctrl-C stops server without deleting state. Use port 0 if occupied. |
| `cycles` | List cycles. |
| `view REQ-001` | JSON: cycle, entries, counts, defects, full events. |
| `next REQ-001` | Next pending or retest case, prioritized P0→P3, or null. |
| `link-script REQ-001 TC-CART-001 scripts/cart.py` | Record a real existing script on a pending/retest entry and library case; original expectations remain frozen. |
| `status REQ-001 TC-CART-001 running` | Start new attempt; inspect returned entry for attempt number. |
| `status REQ-001 TC-CART-001 passed --attempt 1 --actual "AC-01: total displayed 53; matched expected 53" --assertions-file .qa/step-results.json --evidence cycles/REQ-001/evidence/TC-CART-001-a1.png` | End attempt with evidence. Use one --evidence per path. |
| `status REQ-001 TC-CART-001 failed --attempt 1 --actual "Expected 53, actual 29" --assertions-file .qa/step-results.json --evidence cycles/REQ-001/evidence/TC-CART-001-a1.png` | Record failure and create defect. |
| `status REQ-001 TC-CART-001 blocked --actual "Login unavailable"` | Record impediment. |
| `status REQ-001 TC-CART-001 retest --actual "Build abc123 contains fix"` | Queue another attempt, preserving old history. |
| `defect REQ-001 1 resolved --reason "Attempt 2 passed on abc123"` | Close defect only after successful retest; `waived` requires user-approved risk, `open` reopens. |
| `report REQ-001` | Write report.json and report.md into cycle directory. |
| `close REQ-001` | Freeze closed cycle, generate report. |
| `close REQ-001 --accept-risk "Approved by owner: ..."` | Only after explicit user acceptance of unresolved failures/gaps; recorded as residual risk, not full pass. |

Use the dashboard to create cycles, select existing library cases, view requirements, filter status, manually start or update cases, record actual evidence paths, review defects, audit history, and close/export. It polls every 1.5 seconds and presents CLI updates. The UI does not execute test scripts or author case definitions; that stays with the Agent through CLI. Its status buttons call the same state validator as the CLI. Dashboard files are static bundled assets; the Python server is required for shared state, not a cloud app.

## State model

`pending → running → passed / failed / blocked / skipped`
A pending/retest entry can also directly become blocked/skipped with an explanation. Terminal entries → retest → running. Every start increments attempt. Every update appends an event with timestamp, actor and actual/evidence. A failed result opens a defect record. Individual attempts may each have a failure record. Explicitly resolve or waive each open defect, not just the last one.

A cycle begins planning, changes to executing with the first running entry, and is closed only with nonempty terminal cases. No adding cases or status changes once closed. If coverage changes or expectations are revised, update the library and start a new cycle; previous snapshots remain useful for history. You may include additional new case IDs in an open cycle; report why scope grew.

## Artifact layout

```
PROJECT/
  .qa/
    workspace.sqlite3        # local source of truth, do not edit or commit
    cases.json               # export for Git/other devices; import to new database
    scripts/                 # reusable automation code, reviewed by user
    fixtures/                # synthetic fixture data
    cycles/
      REQ-001/
        requirement.md       # recommended human source; DB holds snapshot
        evidence/            # private unique paths per attempt
        report.md            # generated traceability report
        report.json          # frozen result snapshot incl. events
```

Cycle records persist in the DB across restarts. Export reports after important run batches and before handoff. For collaboration, export case definitions and reports, or copy the closed database consistently (stop dashboard/other writers first), not a live SQLite file. Imported cases restore definitions, not previous execution records. Evidence file contents must be protected and should not be overwritten; the DB records links, not embedded bytes. The server only accepts local requests, validates a session token for API access and does not serve arbitrary project files. Local machine users with filesystem access are trusted; do not expose this server on a network or share its token.

## Release report

Report total and per-status counts, AC coverage, missing/blocked cases, defects and their states, build/environment, evidence and repeatable scripts. A pass rate without total scope and reasoned exceptions is misleading. If some P0/P1 are not passed, report no clean signoff even if risk is accepted.

For manual result recording, --assertions-file contains a JSON array using the assertion schema in v2-execution.md (step, observed, ok, evidence). Every assertion references actual evidence. UI tags require fresh PNG/JPEG screenshot(s) per executed step. Use separate paths for every attempt. Dashboard result dialogs collect the same step evidence and validate before saving. Cycle report.html includes images and hash information.

New cycles in v2.2 require set-plan, coverage and review-plan before running. See industry-review.md. Start serve first and publish progress before lengthy work; do not wait for tests to finish before sharing the local URL.
