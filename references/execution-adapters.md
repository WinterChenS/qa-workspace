# Executor integration: Anvil, Ego Lite, and other local tools

The skill is an execution-agnostic manager, not a browser automation implementation. Anvil's host exposes its own WebView/browser tools. Their exact schemas are runtime-dependent; discover the available native tools from the current Agent session and use their documented calls. No tool names or RPC endpoints are assumed. Do not replace Ego Lite with Playwright simply because examples mention it.

## Open the QA dashboard separately

Run qa.py serve in a persistent terminal/task; it prints the URL. Open that URL as a dedicated trusted local tab in Anvil. Keep the system-under-test tab/window and dashboard tab distinct; do not accidentally operate the dashboard when executing a case. If there is no WebView open tool, show the exact URL to the user and continue CLI-first.

## Adapter contract (conceptual, not a fake API)

- prepare(target, environment, case): initialize target, authenticate using permitted test credentials, seed safe fixtures, record build/version.
- execute(step): perform the actual operation through the host browser, desktop, API tool or existing runner.
- assert(expected): read independent state and compare against the case expectation. Return observed value.
- collectEvidence(case, attempt): capture real screenshots/traces/logs into the local cycle evidence directory.
- teardown: restore only test-owned data when appropriate.

Call the actual host tools as exposed. If the host does not expose an action (e.g. file chooser, network capture), use a supported alternative or mark blocked rather than fabricating results.

## Native desktop

See [desktop-testing.md](desktop-testing.md) for dependency discovery, install approval, native app scope, screenshots, reusable desktop wrappers and hybrid testing.

## Script promotion

Use real project-native tests or a wrapper around a **documented** Ego Lite CLI/RPC/export mechanism if available in that environment. Browser tools that only exist within an Agent session cannot automatically become standalone scripts; save a reusable case plus a documented Agent procedure when a stable programmatic adapter does not exist. Do not invent a command or claim independent replay works without testing it.

Store script under .qa/scripts/, keep secrets outside, use environment variables/config for target, and design it to return actual assertions (e.g. exit code and structured output). Prefer idempotent test data and explicit environment checks. Verify against the target, record execution evidence, and link it with link-script. On future runs, use the script when its environment and assumptions still hold, otherwise execute the case manually through Agent tools and record why.

## Failure triage

Distinguish confirmed product bug, broken locator/test assumption, transient environment, missing permission/tool and ambiguous behavior. For a genuine product bug, report reproduction steps, desired vs actual, evidence, severity and affected AC. Do not automatically modify application code merely to make a test green. If explicitly asked to fix, keep original expectations, apply the smallest correct fix, rerun the affected case and impacted regression set. Avoid unlimited retries: if two diagnostic attempts cannot resolve a blocker, report it.
