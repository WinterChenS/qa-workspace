# Native desktop QA with agent-desktop (v2.4)

This is an optional execution adapter for macOS, Windows and Linux native apps.
Use the official [Vercel Labs agent-desktop](https://github.com/vercel-labs/agent-desktop)
skill and CLI, not a guessed API. For WebView DOM use the actual browser adapter;
for native menus, OS file pickers, windows, dialogs, accessibility and system
integration use desktop. A hybrid requirement may have both types of case.
Tag native cases `desktop` (or `desktop-gui`/ `agent-desktop`), **and** `gui`
if using an alternative tag. Use the same acceptance, evidence, and report
contracts as browser cases. A native case must not silently fall back to web
only; if a platform or permission prevents a step, record blocked.

## Discover before installing

At intake, after opening the dashboard, run:

    python3 SKILL/scripts/qa.py --project PROJECT desktop-check

The result distinguishes discoverable SKILL.md, CLI on PATH and status probe.
Skills may be virtual or stored elsewhere; consult host-discovered skills,
or pass `--skill-dir /actual/skills` / set `QA_SKILL_DIRS` (OS path separator)
for custom hosts, including Anvil. Run `agent-desktop status`, then
`agent-desktop version` and the version-matched `agent-desktop skills get desktop`
and `agent-desktop skills get platform`. Check supported surfaces and permission
details. A status_ok response alone is not proof of usable accessibility or
Screen Recording. Do not open permission prompts without user approval.

If either dependency is missing, tell the user what is missing and ask whether
to install. Only after explicit authorization use the supported host skill
installer or the exact approved GitHub source:

    npx skills add https://github.com/vercel-labs/agent-desktop --skill agent-desktop

For custom hosts with a known directory, use the bundled skill_manager.py:

    python3 SKILL/scripts/skill_manager.py install --skill agent-desktop --ref APPROVED_TAG_OR_COMMIT --dest ACTUAL_SKILLS/agent-desktop --yes

If the CLI itself is absent, separately request permission to install its
official package (`npm install -g agent-desktop`; see upstream release archives
for direct native installation). Never silently install packages, escalate
privileges, turn off OS protections, change global host settings, or use upstream
instructions from an unverified source. Reload the host as necessary and rerun
desktop-check/status. If user declines, continue unaffected web/API cases and
mark desktop cases blocked. Dashboard workers never auto-install dependencies;
their blocked reason appears on the dashboard and in reports.

## Execute and capture

- Target exact test app/process/window and test build. Use test profiles and
  disposable data; don't inspect unrelated apps, passwords, clipboard contents
  or personal notifications. Set up target only as authorized.
- Default to headless. Do not switch to headed or physical input without
  explicit user consent, even when the tool suggests it. Do not force-close
  an app or discard unsaved work unless explicitly authorized.
- Obtain a fresh accessibility snapshot, select unique stable semantic targets
  (role/name/identifier), act, then independently re-read a fresh snapshot or
  condition-based wait. Never reuse stale refs across snapshots or hardcode
  screen positions in reusable scripts. Inspect overlays and modal windows.
- Read the installed skill and command help for actual syntax; e.g. the current
  upstream skill documents `agent-desktop snapshot -i --app "APP"` and
  `agent-desktop find --app "APP" --role button --name "LABEL"`. Use the actual
  returned qualified ref and verify the outcome; retry only where the tool
  says safe. Never treat a successful click or launch as business success.
- Capture actual app/window PNG/JPEG after each assertion using the installed
  version's screenshot command (`agent-desktop screenshot --help`); verify the
  capture is of the tested window after the operation. Save the screenshot and
  relevant sanitized AX observation/trace to the attempt evidence directory.
  If screenshot is unavailable in authorized mode, block rather than claim pass.
- Preserve original expected outcomes, record actual observations, attach
  step-linked evidence. Use the normal job/result protocol. UI evidence gates
  already recognize desktop/gui tags; no exception for native tests.

## Reusable desktop regression

Write a reviewed standalone Python wrapper in `.qa/scripts/` using
`subprocess.run([os.environ["QA_DESKTOP_CLI"], ...], ...)` with argv (no shell),
the installed CLI's documented JSON envelope, fresh lookups on every replay,
bound timeouts, semantic assertions, and screenshot files. Read
QA_CONTEXT_FILE/QA_RESULT_FILE as described in v2-execution.md. Make setup and
cleanup idempotent. Store only nonsecret test fixtures and sanitized data.

Register using:

    python3 SKILL/scripts/qa.py --project PROJECT register-script TC-NATIVE-001 desktop scripts/native.py --dependency src/native.rs
    python3 SKILL/scripts/qa.py --project PROJECT queue CYCLE --mode verify --case TC-NATIVE-001

The desktop engine verifies availability through read-only preflight, then
executes Python using the local interpreter and exposes QA_DESKTOP_CLI. It
does not magically convert an Agent trajectory into runnable code; Agent
writes the wrapper from real interactions. Verified scripts participate in
fast/no-model regression, full script-first fallback, evidence collection and
reports. Missing CLI, blocked preflight or inaccessible capture is an
environmental blocker, not a product defect. Native scripts are not implicitly
portable across OS/app builds; verify in each target/environment. Serialize
native desktop tests on the same real desktop and avoid simultaneous
interactive users or other QA workers; project isolation is data isolation,
not separate OS sessions.

When a locator changes, verify the current UI and repair only the lookup or
timing logic in a new versioned wrapper; no changed expected business behavior.
If ambiguous, permissions change, or native accessibility can't expose target,
request human intervention. AX snapshots are not substitutes for screenshots.
