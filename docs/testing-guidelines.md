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
`main`. It separates tests by the system boundary they protect. The jobs below
without a stated trigger run on every pull request and `main` push; conditional
jobs run only when their path filter matches. All Python matrix jobs build the
Python distribution and smoke CLI entry points.

### Code quality & WebUI

Runs Ruff, tracked-text encoding hygiene, committed change-range whitespace
checks, JavaScript syntax checks, and every `frontend_node` test. Node.js is
required; Node-dependent tests must not silently skip in this job.

### Linux Python

Python 3.13 runs the main no-hardware suite. Python 3.10, 3.11, and 3.12 run
an explicit set of compatibility tests for model profiles, exact-scope
support, stop/cleanup, CLI/Worker, WebUI, and simulation contracts.

### Windows Python

Python 3.10, 3.12, and 3.13 run cross-platform Windows-specific behavioral
contracts and source-level package/layout contracts. Python 3.10/3.12
additionally run a small PowerShell-to-Python boundary smoke suite
(`windows_boundary_smoke`), which includes the release-acceptance entry
rejection cases: their version and output-root checks are delegated to the
Python release tooling, while an unsupported target is still rejected first by
the PowerShell entry point's validation helper, before Python runs. This keeps
those cases covered on every pull request and `main` push without triggering
the full PowerShell validation job for release-tooling-only changes.

### Windows PowerShell validation

Trigger: the `windows_validation` path filter (Core/CLI Python, validation
scripts and their tests, and shared dependency/workflow inputs).

Runs the `windows_powershell` tests in `tests/cli/test_cli_wrappers.py` and
`tests/cli/test_live_artifact_privacy.py`: wrapper runtime behavior and
preflight/live PlanOnly boundaries.

### Packaging validation

Trigger: the `packaging_validation` path filter (Core/CLI Python, the shared
PowerShell validation and artifact-privacy helpers,
`tests/packaging/test_validation_helpers.py`, and shared dependency/workflow
inputs).

Runs only the `windows_powershell` tests in
`tests/packaging/test_validation_helpers.py`, covering the shared validation
helpers. Wrapper and live-validation behavior stays with Windows PowerShell
validation above.

### Release Acceptance validation

Trigger: only when the `release_validation` path filter matches (release
scripts and Python release tooling, the Build Windows workflow, the two
release-tooling contract test files, and shared dependency/workflow inputs),
on pull requests and `main` pushes.

Runs only the focused Python release-tooling contracts
(`test_release_acceptance.py` and `test_release_artifacts.py`); it never runs
the complete suite.

### Windows packaging smoke

Trigger: the `packaging` or `release_layout` path filter (package, Core/CLI/
WebUI, Desktop, or build-input changes).

Performs a real PyInstaller/Electron Desktop build and packaged CLI/Launcher
smoke. When release-layout inputs change, it builds the release layout once
instead and checks the ZIP, wheel, sdist, and packaged entry points. This
smoke is **not** formal release acceptance and produces no releasable
artifacts.

The path filter uses separate `windows_validation`, `packaging_validation`,
`release_validation`, `packaging`, and `release_layout` outputs, so each
conditional Windows job runs only for the inputs it actually tests or builds
with. Invalid or inaccessible change-detection data must fail the workflow
rather than report an accepted result without validation. None of these jobs
executes a full formal release acceptance or contacts real instruments:
no-hardware tests never open physical VISA resources, and real-instrument
validation is opt-in and operator-controlled.

## Formal Release Acceptance

`release-acceptance.ps1` remains a separate, explicitly invoked formal release
candidate gate. The four PowerShell build/acceptance scripts are thin entry
points over the shared Python release tooling (`scripts/release_tool.py` with
`scripts/release_builders.py`), so ordinary bundle/Desktop/release builds and
formal acceptance share the same builders. Acceptance runs these steps in
fixed order:

1. Verify a clean, unchanged committed `HEAD`.
2. Run the entire no-hardware workspace once, in order (`-m "not hardware"`);
   no earlier test result is reused.
3. Build the release artifacts once from one source snapshot, without
   overwriting an existing version directory.
4. Validate layout, metadata, and licenses, check SHA-256 digests, and run
   packaged CLI/Launcher/Worker/Host smoke.
5. Install the wheel and then the sdist separately with locked dependencies.
6. Run preflight and PlanOnly.
7. Verify the final SHA-256 digests of the original artifacts handed off by
   this same run, on the unchanged commit.

Passing CI packaging smoke does not authorize a GitHub Release or promote any
live support scope. The existing manual `Build Windows` workflow provides
build artifacts and optional draft release handling; its `release` mode
invokes `build_release.ps1`, not formal `release-acceptance.ps1`. A Draft is
created only when explicitly requested from `main` after a passing acceptance
whose downloaded artifacts and report are re-verified against the accepted
commit; before creating it, the workflow also checks that `main` still equals
the accepted commit and that the version tag and any existing Release for it
are unused.
