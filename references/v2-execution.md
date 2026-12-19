# v2 job execution contract

Python and SQLite manage the lifecycle. The runner uses existing installed browser/Agent/framework executables; it does not bundle a model, browser, or new OS sandbox. Only run trusted project code against authorized nonproduction targets. Newly Agent-generated code is independently executed only with explicit owner opt-in. Retain host permissions.

## CLI
Use QA as shorthand for python3 "<skill>/scripts/qa.py" --project "<project>" (Windows: py -3).

| Command suffix | Effect |
|---|---|
| configure-agent pi --timeout 300 | Installed Pi CLI, RPC mode; not an existing embedded Anvil session |
| configure-agent claude / codex / opencode | Use installed Agent CLI |
| configure-agent custom --argv-json '["/path/to/bridge","qa"]' | User-configured executable host bridge; prompt appended as final argument |
| configure-agent pi --allow-generated | Explicit opt-in to execute fresh generated candidates |
| configure-agent none | Disable Agent fallback |
| register-script TC-001 python scripts/tc.py --dependency src/cart.py --dependency 'src/cart/**/*' | Register reviewed script bytes and dependencies; engines python, node, ego, desktop (Python wrapper around agent-desktop CLI) |
| assets | Effective script states, fingerprint, version, verification timestamp |
| asset-history TC-001 | Audit |
| retire-script TC-001 --reason "Feature removed" | Stop executing deprecated asset |
| export-assets / import-assets .qa/script-assets.json | Portable registry, imported definitions require fresh verification |
| queue REQ-001 --mode verify --case TC-001 | Independent replay of registered script |
| queue REQ-001 --mode fast | Verified-only, never uses model |
| queue REQ-001 --mode full | Script-first, Agent fallback, one bounded locator/timing heal |
| queue REQ-001 --mode agent --case TC-002 | Force Agent exploration or maintenance |
| work --once | Claim and execute one job synchronously |
| work | Persistent worker (serve starts one automatically) |
| jobs --cycle REQ-001 / batches REQ-001 | Job state and generated report locations |
| cancel J-... | Cancel queued or interrupt running child |
| recover-interrupted --previous-worker-stopped | Stop previous worker first, then mark interrupted jobs and report |

Omit --case for all, repeat for multiple. Running a closed cycle creates a fresh regression cycle using current library definitions. Create a new feature cycle for changed requirements. A skipped fast job does not overwrite prior case status. A batch is not a release signoff.

Every completed batch automatically writes report.md, report.json and report.html in .qa/cycles/<id>/runs/<batch>/. The dashboard previews/downloads reports, shows job logs, and refreshes the shared database. Batch versus cycle counts are separate; all cases need terminal status to close; active jobs prevent closure. Recovery is explicit after a crash, never blindly duplicate a potentially running job.

## Result contract

The executor receives QA_CONTEXT_FILE (absolute JSON file with case, target, environment, job, evidence directory, result filename), QA_RESULT_FILE, QA_CASE_ID, QA_TARGET and QA_EVIDENCE_DIR. Ego scripts receive injected JavaScript QA_CONTEXT because a separate browser process may not inherit CLI environment. Consult installed Ego help and skill for version-specific APIs. The runner passes the script through stdin to ego-browser nodejs; stable locators are required, never persistent temporary snapshot refs.

Python/Node/native wrappers read QA_CONTEXT_FILE and write actual JSON to QA_RESULT_FILE. Ego can write result JSON or print one output line starting QA_RESULT followed by a space and JSON. Example shape (use actual job/evidence IDs, not samples):

```json
{
  "case_id": "TC-CART-001",
  "status": "passed",
  "actual": "Step 1 quantity 2; step 2 subtotal 53.00",
  "assertions": [
    {"step":1,"observed":"2","ok":true,"evidence":["cycles/REQ-001/evidence/J-abc/script/step1.png"]},
    {"step":2,"observed":"53.00","ok":true,"evidence":["cycles/REQ-001/evidence/J-abc/script/step2.png"]}
  ],
  "evidence": ["cycles/REQ-001/evidence/J-abc/script/step1.png","cycles/REQ-001/evidence/J-abc/script/step2.png"],
  "failure_kind": "unknown"
}
```

Only status passed, failed, blocked is accepted. Pass needs successful process exit and all 1-based step assertions true; fail needs an observed false assertion. Both need real evidence files inside this specific job stage (separate from execution.log). Every assertion must reference its own evidence path(s); UI/browser/desktop/mobile/e2e/visual/gui tests require a valid fresh PNG or JPEG image linked to each executed step. The original screenshot shows actual tested target and observed state, not the QA dashboard. The manager checks file format, size, timestamp, hashes and prevents reuse of an earlier attempt path. PNG/JPEG validation does not prove authenticity; the Agent must use the actual tool and review observed content. Blocked requires reason; a runner/network error without result is blocked, never green. failure_kind is product, locator, timing, environment, requirements or unknown. A script that exits zero but does not actually check the target is not a valid script. The manager validates shape/evidence existence; code review and authentic observations are still required.

An Agent can additionally output:

```json
"candidate":{"engine":"ego","path":"scripts/ego/TC-CART-001-v2.js","dependencies":["src/cart/**/*"]}
```

Generate a fresh versioned file preserving frozen expectations. Do not overwrite old script or alter product code. When --allow-generated is configured and exploration passes, the worker registers the candidate and executes independent replay. Only a successful independent run with complete assertions promotes it; if it fails mark needs_human. Without opt-in candidate stays in job result for review/registration. Model output alone is not validation.

## Change detection and self-healing

missing → generated → verified; then stale (case revision, dependency or Git changes) or needs_review (script changed/missing). Fast mode also checks target/env and case version. Full mode can revalidate stale code with unchanged reviewed script and unchanged expectations, then update fingerprints. Specific nonsecret dependency globs are best; fallback hashes Git HEAD, tracked diff and untracked files/status. Non-Git projects require explicit dependency mapping to detect application changes. Avoid secrets/build dirs; max 500 mapped files.

On locator/timing failure, full mode invokes one Agent repair attempt and preserves original failure evidence. The Agent receives frozen steps and actual logs, must propose a new file; a real business mismatch must not be healed by weakening assertions. If no verified candidate results, mark human review. Requirements changes need revised case design and review. A valid regression script can correctly detect a product bug and remain a valid asset. Register changes only after review; use explicit opt-in for generated code. On POSIX cancel terminates subprocess group; on Windows stops child process, external browser processes may require cleanup.

## Anvil / portable adapters

Pi uses pi --mode rpc --no-session and JSONL prompt, waits for agent_settled or actual process exit and validates result. Older versions can differ; check installed CLI. External adapter does not automatically inherit the Anvil embedded Pi native browser tools. If Pi isn't on PATH or host browser tools are needed, provide a custom executable bridge into Anvil's existing session service, using authorized host tools, prompt, stream, result and completion. No undocumented Tauri API is assumed. Claude, Codex, OpenCode use installed headless CLI and their ordinary permission controls. Custom adapter takes prompt as final argv argument and QA_* variables in environment. Use actual installed model and tools; if missing, report blocked. No token cost for verified-only replay through script executors.

Reviewed references: https://github.com/garrytan/gstack/blob/main/docs/skills.md ; https://github.com/obra/superpowers ; https://playwright.dev/docs/test-agents ; https://github.com/petrkindlmann/qa-skills ; https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/rpc.md ; https://github.com/citrolabs/ego-lite/wiki/Ego-Browser-CLI-Architecture

Evidence reports include expected/observed, step pass/fail, SHA256 and embedded previews; image payloads are capped at 16 MiB per report, larger evidence links remain in the project. Screenshot integrity is checked again at report/view time. Do not export/share private screenshots without reviewing them.

See industry-review.md for the required structured plan/review gate and live progress contract. For script progress print QA_PROGRESS followed by JSON with message and step, flush stdout. This is telemetry only, not evidence.
