# Designing reusable test cases

Import a JSON array. Use [assets/templates/cases.json](../assets/templates/cases.json) as a shape example; never import its sample data into the user's real project by accident. Each case contains:

- id: stable unique ASCII identifier, e.g. TC-CART-001. Do not renumber existing cases.
- title, module: descriptive strings.
- priority: P0 critical, P1 important, P2 normal, P3 lower.
- requirements: nonempty list of real acceptance-criterion IDs or requirement references.
- preconditions: list of environment, test data and state prerequisites.
- steps: nonempty list of objects with action and expected text; assertion is specific and observable.
- tags: list for smoke/regression/UI/API/desktop and risk classification.
- script: null or the existing path relative to project .qa, under scripts/. No arbitrary execution through the manager.

Use existing acceptance criteria and inspect changed code where available. Include success, validation, empty/edge/boundary, permission, state-transition, error/retry/recovery and relevant concurrency paths. Avoid testing irrelevant dimensions purely for checklist completion. Link each criterion to one or more cases, and identify gaps. Split different business outcomes into separate cases rather than chaining dozens of assertions in an opaque mega-case.

First inspect the current library. Reuse when the intent and expected behavior match. When the case genuinely changes, import the revised case under the same ID; versions increment only on content change. The existing cycle snapshots do not change. Export `.qa/cases.json` after revisions. Prefer storing fixtures and durable wrappers separately rather than embedding large data in case text.

## Evidence

An actual result should state the observed values against expectations and the build/environment. Save a trace, screenshot, console/log extract or assertion transcript in `.qa/cycles/<cycle>/evidence/<case>-a<attempt>-<unique>.<ext>`; pass/fail requires a nonempty actual result and at least one existing evidence file. The manager checks path and existence, not the truth of the assertion; the Agent is responsible for authentic evidence. Never duplicate a prior run's screenshot, invent outcomes, or treat finishing clicks as passing. Scrub secrets and unnecessary personal data. The dashboard supports recording paths but deliberately does not serve evidence files; inspect via the trusted local file tool.

Use ui/browser/desktop/mobile/e2e/visual/gui tags for cases testing visible UI; these require a valid fresh PNG/JPEG screenshot per asserted step. Other test layers still need real log/trace/assertion evidence for each executed step.
