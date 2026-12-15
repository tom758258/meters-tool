# Testing Guidelines

This project uses tests to protect public contracts, safety boundaries, and
documented integration behavior. Tests should avoid freezing incidental wording
or implementation details that contributors can reasonably change without
breaking users.

## What To Test

- Public Python APIs, component ownership boundaries, console entry points, JSON
  and JSONL schema fields, HTTP endpoints, request payload names, and stable DOM
  IDs or form `name` attributes used by automation.
- Instrument safety behavior, including cleanup order, stop/release behavior,
  trigger read-path selection, and validation limits that prevent risky runs.
- Documentation structure that affects users or maintainers: live links,
  component ownership, stale renamed paths, private lab information, and
  durable contract headings or schema tokens.

## What Not To Freeze

- README prose, exact sentence wording, status-style sections, release counts,
  generated summary totals, or unordered lists where order is not part of the
  contract.
- WebUI layout details such as CSS colors, grid measurements, panel order,
  button text, helper function names, local JavaScript variable names, or query
  selector implementation details.
- Documentation examples by exact line count. Prefer checking that runnable
  examples use the intended entry point and that fallback examples are clearly
  framed as fallback, alternative, or development usage.

## Documentation Tests

Documentation tests should prefer structural checks over prose checks:

- Verify that linked files exist and old public paths are not referenced.
- Check durable headings, contract revision tokens, schema field names,
  names, import names, and safety/privacy boundaries.
- Do not require full paragraphs or exact natural-language sentences unless the
  sentence itself is a public warning, legal/safety boundary, or contract text.

## Frontend Static Tests

Static WebUI tests should protect the integration contract:

- Stable element IDs, form `name` attributes, `data-mode-scope` and
  `data-measurement-scope` attributes.
- HTTP endpoint URLs, request payload field names, response field names used by
  the UI, and the presence of SSE with polling fallback.
- Numeric limits that mirror CLI/Core validation.

Avoid asserting CSS values, exact HTML ordering, visible copy, JavaScript helper
function names, or local variable names unless a detail is intentionally exposed
to users or automation.

## Review Standard

When adding a strict assertion, make the reason clear in the test name or nearby
code. Strict tests are appropriate when the checked detail is a public contract,
an instrument safety boundary, a privacy boundary, or a component ownership rule.

## Continuous Integration Responsibilities

The `Tests` GitHub Actions workflow runs for pull requests and pushes to
`main`. It separates tests by the system boundary they protect:

- **Code quality & WebUI** runs Ruff, tracked-text encoding hygiene, committed
  change-range whitespace checks, JavaScript syntax checks, and every
  `frontend_node` test. Node.js is required; Node-dependent tests must not
  silently skip in this job.
- **Linux Python 3.13** runs the main no-hardware suite. Python 3.10, 3.11,
  and 3.12 run an explicit set of compatibility tests for model profiles,
  exact-scope support, stop/cleanup, CLI/Worker, WebUI, and simulation contracts.
- **Windows Python 3.10, 3.12, and 3.13** run cross-platform Windows-specific
  behavioral contracts and source-level package/layout contracts. Python
  3.10/3.12 additionally run a small PowerShell-to-Python boundary smoke suite.
  All Python matrix jobs build the Python distribution and smoke CLI entry points.
- **Windows PowerShell validation** runs conditionally for Core/CLI Python,
  validation scripts and their tests, and shared dependency/workflow inputs.
  It owns wrapper runtime behavior and preflight/live PlanOnly boundaries.
  **Packaging validation** covers shared packaging helpers.
- **Release Acceptance validation** runs focused release-tool and evidence
  contract tests on relevant pull requests. On relevant pushes to main it
  runs the complete Windows no-hardware suite (including Node and PowerShell
  tests), providing the exact-commit evidence used by Auto acceptance.
  A skipped or incomplete step is not eligible evidence.
- **Windows packaging smoke** runs conditionally on package, Core/CLI/WebUI,
  Desktop, or build-input changes. It performs one real PyInstaller/Electron
  build. When release-layout inputs change, it builds the release layout once
  and uses the shared release tool for ZIP, distribution metadata, isolated
  install, and representative packaged CLI/Worker/Host/Launcher smoke.
  This smoke is **not** formal release acceptance and produces no releasable artifacts.

The path filter uses separate `validation`, `packaging`, and `release_layout`
outputs. Release tooling and its directly affected tests are included in the
relevant validation paths. Invalid or inaccessible change-detection data must
not authorize an accepted result without validation. No-hardware tests never
open physical VISA resources; real-instrument validation is opt-in and
operator-controlled.

`release-acceptance.ps1` remains a separate, explicitly invoked formal release
gate backed by the shared Python release tool. It requires a clean, unchanged
committed HEAD, complete no-hardware test evidence, a single source snapshot,
actual build/install/packaging smoke, and original artifact hashes. Auto reuses
only eligible evidence for the same commit: a compatible local cache, or a
successful exact-commit Tests run with the complete Windows test step. Missing,
incomplete or inaccessible evidence runs the full suite; a confirmed CI failure
blocks Auto. Full always reruns the suite. Local acceptance requires no GitHub
token. Raw command logs stay local to the run; the workflow uploads the report
and summary separately from the four release assets.

The manual `Build Windows` workflow retains the four build modes; `release`
invokes `build_release.ps1`, not formal acceptance. `test_mode` only applies
to formal acceptance. The optional `create_draft` is false by default and
requires passing acceptance on main. The Draft job re-verifies the report and
downloaded assets, checks current main and unused release/tag, and never
publishes automatically. CI, packaging smoke and release acceptance do not
promote live support or replace physical or interactive GUI validation.
