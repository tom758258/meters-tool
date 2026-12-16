# Contributing to Meters Tool

Contributions are welcome, including issue reports, focused bug fixes,
documentation improvements, tests, supported-model work, and new measurement
or trigger capabilities. Before opening a pull request, read the relevant
component documentation, the public contracts in `docs/contracts/`, and the
[Testing Guidelines](testing-guidelines.md).

Keep each pull request focused. Describe changes to public contracts,
instrument-safety behavior, or support metadata explicitly; do not bundle an
unrelated refactor into a hardware, validation, or documentation change.

## Development Setup

Work from the repository root. The root `README.md` is the source for the
current installation and test commands. For the reproducible development
environment, use:

```powershell
uv venv .venv
uv sync --all-extras --locked --link-mode=copy
```

The root `pyproject.toml` is the single source of truth for Python
compatibility, dependencies, build metadata, package version, and console
entry points. Do not add component-local distribution metadata.

Run focused no-hardware tests for the affected component first, then run the
full no-hardware suite when practical. The root README documents the supported
commands and the repository-local `.tmp_tests` fallback for Windows temporary
directory permission issues.

## Architecture and Ownership

Meters Tool is one distribution with three independent import packages:

* `meters_tool_core` owns instrument, VISA/SCPI, logging, trigger, and runtime
  behavior.
* `meters_tool_cli` owns the command-line adapter and depends on Core.
* `meters_tool_webui` owns the WebUI adapter and depends on Core.

Core must not import CLI or WebUI; CLI and WebUI are peer adapters and must
not import each other. Adapter UI state is not a safety boundary: Core
enforces the product support gate for CLI, WebUI, and direct Core starts. See
[Monorepo Layout](architecture/monorepo-layout.md) for full component
boundaries and architecture ownership rules.

## Testing Expectations

Every pull request needs relevant no-hardware validation: focused Core, CLI,
or WebUI tests; documentation or layout tests when applicable; and the full
suite when practical. Tests should protect public contracts, component
ownership, safety boundaries, stable schemas and endpoints, and private-info
boundaries rather than incidental prose or layout details.

Real-instrument validation is required when a change affects a new model,
measurement capability, trigger workflow, SCPI behavior, VISA/backend behavior,
live transport scope, instrument setup, acquisition, trigger wait, timeout,
cleanup or release behavior, or promotion of a pending live scope. It is not
normally required for documentation-only changes, hardware-independent
refactors, or tests that can fully use simulators or fake instruments.

## Real-Instrument Validation

Live validation is explicit opt-in. Do not scan, infer, or guess a real
resource for unattended tests. Before running the maintained wrapper, confirm
these prerequisites:

* Run `-PlanOnly` first to inspect the plan without opening VISA; a live run
  requires interactive confirmation.
* Ensure no other Meters CLI, WebUI, logger, test process, or external VISA
  application is actively using the same physical instrument. Independent
  concurrent clients can interfere with SCPI command/response ordering or
  instrument state. This is an operator prerequisite; Meters Tool does not
  enforce it with an automatic lock.
* Never place a real VISA resource, complete serial number, private or
  link-local lab address, or personal filesystem path in a commit, issue, or
  public artifact.

Use an operator-provided resource and the maintained wrapper, which selects
target-aware cases, keeps runs bounded, and writes reviewable artifacts:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\live-cli-check.ps1 `
  -Target "<SUPPORTED_TARGET>" `
  -Connection "<usb|lan>" `
  -Resource "<EXPLICIT_VISA_RESOURCE>" `
  -Suite "<SUITE>"
```

Where an optional backend is in scope, pass `-VisaLibrary "@py"`; the wrapper
records the selected backend in its report.

#### Artifact retention

**Never publish `private/`.** Debug runs keep full local raw evidence under
`private/`; only the sanitized `shareable/` artifacts are for sharing.

* **Default (minimal):** the preflight and live CLI validation scripts retain
  only redacted `shareable/report.json` and `shareable/summary.md` for each run
  (per model for preflight). CLI command output is captured in memory when
  practical, while required CSV/JSONL files remain temporary until assertions
  and report generation complete. The minimal shareable report inlines
  validated CSV header, row count, measurement type, and unit evidence (no
  measurement values or trigger metadata). Minimal shareable reports may
  support reviewed exact-scope promotion when they contain the required case,
  data-integrity, identity, error, and cleanup evidence; a PASS alone never
  promotes support.
* **Debug (`-DebugArtifacts`):** keeps the original private raw artifacts and
  detailed shareable artifacts for investigation: full local raw evidence
  under `private/` and sanitized detailed artifacts under `shareable/`.
* **Failure:** a shareable generation failure fails closed and retains only a
  redacted `private/error-summary.md`. Missing, empty, malformed, or
  unsupported shareable evidence also fails closed rather than exposing raw
  data.

### New Models and Capabilities

Every new `InstrumentProfile` must explicitly declare a unique stable
`model_id` in lowercase hyphenated form, following the current format such as
`keysight-34461a` or `keysight-34460a`. Keep the canonical instrument `model`
token separate, and do not generate the model ID at runtime from vendor or
display text. Keep the ID unique across the registry and prevent cross-profile
collisions among canonical models, model IDs, and aliases.

Add registry consistency, lookup, and normalization tests for every profile
identity change. Preserve canonical requested-model output: requested-model
normalization returns `model`, while stable-ID normalization returns
`model_id`. Keep the maintained validation/release wrapper target inventory
aligned exactly with Core model IDs and cover that equality in tests.

Adding a model ID registers stable Core identity only. It does not make the
model Product-open, introduce `candidate`, `catalog_only`, `de_scoped`, or
`product_active` lifecycle state, or change Product/Validation policy modes.
Live support remains governed separately by exact workflow, connection,
measurement, and trigger-mode support metadata plus evidence-backed promotion.

When the maintained wrapper already supports a target, suite, or case,
contributors must use it for repeatable validation and formal pull-request
artifacts. For a new model, capability, workflow, or validation case, the usual
order is:

1. Implement the model/profile capability, SCPI path, hard limits, and request
   validation.
2. Register the measurement or trigger-mode feature as `feature_pending` in
   every exact transport/backend connection scope intended for validation.
3. Add simulator or fake-instrument no-hardware coverage, including policy
   inventory consistency and fail-closed missing-metadata cases.
4. Use the hidden validation mode or maintained wrapper with an explicit
   resource and bounded counts/timeouts. Extend the wrapper only when a small,
   repeatable case fits its current architecture.
5. Attach the automatically redacted `shareable/report.json` and `shareable/summary.md`
   with sufficient exact-scope case, result, error, CSV validation and cleanup evidence.
   Use `-DebugArtifacts` when complete raw evidence is needed for diagnosis.
6. Obtain maintainer review of the implementation and exact-scope evidence.
7. Promote the exact feature metadata and public documentation later, as an
   explicit reviewed decision. Passing evidence does not promote it
   automatically.

#### Support-Policy Granularity

Meters support policy is intentionally workflow-centric. Do not copy a
command-centric support matrix from another instrument project merely for
structural consistency.

The current independently promotable live workflow is
`start-trigger-record`. Its policy is evaluated by exact detected model,
transport, backend, measurement, and trigger mode. Internal acquisition phases
such as setup, initiate, wait, fetch, buffer drain, stop, cleanup, release, and
their low-level SCPI operations remain implementation details of that complete
workflow.

When contributing a new measurement or trigger capability to an existing
workflow:

* register the stable categorical feature as `feature_pending` in every exact
  connection scope intended for validation;
* preserve request validation, profile limits, simulator or fake-instrument
  coverage, cleanup, and release behavior;
* validate the complete workflow rather than claiming support from an isolated
  setup or query command; and
* promote only the exact reviewed feature and connection metadata.

When contributing another independently callable live workflow:

1. Define a separate workflow-level support policy.
2. Identify only the stable categorical features that require independent
   hardware evidence.
3. Register exact model, transport, backend, and pending feature scopes.
4. Add fail-closed metadata consistency and runtime lookup tests.
5. Add bounded maintained-wrapper cases and reviewable artifacts.
6. Promote the workflow or individual features only through a later explicit
   metadata and documentation decision.

Do not register low-level setup, query, fetch, stop, cleanup, or release
operations as separate Product capabilities unless they become independently
callable public workflows with their own stable contract and evidence boundary.

Missing feature metadata is not `feature_pending`. A contributor must add an
explicit pending entry for each profile-supported measurement and trigger mode
in every intended exact connection scope. Runtime lookup fails closed when an
entry is missing even if consistency tests were not run.

The wrapper is a validation harness, not a general product interface. It may
use the hidden CLI option
`--validation-allow-pending-live-support` for known pending live scopes. This
is an internal contributor/validation-harness option, deliberately absent from
normal CLI help; it is not a general `--force` switch. It does not bypass model
or profile recognition, hard profile limits, IDN checks, request validation,
unsupported workflows, buffer limits, current-terminal safety restrictions,
trigger safety rules, missing support metadata, or cleanup and release
behavior. It permits only explicitly registered `transport_pending`
connections and `feature_pending` measurement/trigger-mode entries. Do not use
it in root README examples or normal CLI guidance.

When adding a new model, workflow, capability, or validation case that the
wrapper does not support yet, an advanced contributor may invoke the hidden
CLI mode directly for bounded bootstrap validation only after:

* Core recognizes the model/profile;
* capability definitions and hard limits are implemented;
* request validation is in place;
* the exact transport/backend scope exists with `transport_pending` when the
  connection itself is pending;
* each required measurement and trigger-mode entry exists with
  `feature_pending`; and
* simulator or fake-instrument coverage has been added.

The direct bootstrap command is shaped like this:

```powershell
.\.venv\Scripts\python.exe -m meters_tool_cli `
  start-trigger-record `
  --validation-allow-pending-live-support `
  --resource "<EXPLICIT_VISA_RESOURCE>" `
  --model "<EXPECTED_MODEL>" `
  --measurement "<MEASUREMENT>" `
  --trigger-mode "<MODE>" `
  --max-samples "<BOUNDED_COUNT>" `
  --timeout-ms "<BOUNDED_TIMEOUT_MS>" `
  --csv "<ARTIFACT_PATH>" `
  --status-format jsonl
```

Use an explicit operator-provided VISA resource, bounded sample or trigger and
sample counts, and a bounded timeout where applicable. Write JSONL status and
CSV output to dedicated artifact paths. Preserve the exact command, stdout,
stderr, JSON/JSONL, CSV, exit code, errors, timeouts, partial results, and the
cleanup/release result.

This direct CLI path is contributor-only bootstrap validation for a new target
or case that the maintained wrapper does not support yet. Do not use it when an
equivalent wrapper target and case already exist. A contribution should then
extend `scripts/live-cli-check.ps1` with a repeatable target, suite, or case
when appropriate and use the maintained wrapper to produce the formal
pull-request validation artifacts. Direct bootstrap validation does not make a
scope publicly supported.

## Live-Validation Pull Requests

When live behavior is in scope, attach reviewable validation evidence rather
than only reporting success in prose. Include:

* repository commit SHA, package version, and relevant PR revision;
* detected manufacturer/model from `*IDN?`, firmware when available, and the
  expected-model guard (redact complete serial numbers);
* connection type and VISA resource type, plus system VISA or an explicit
  backend, without private connection details;
* exact wrapper invocation, target, connection, suite, selected cases, backend,
  and whether the result was plan-only or live;
* the complete minimal `shareable/report.json` and `shareable/summary.md` with
  inlined CSV verification evidence; include more detail only when using `-DebugArtifacts`;
  and
* exit codes, captured row counts, errors or failures, skipped cases, partial
  output, and cleanup/release results.

Report failures as evidence too. Preserve failed cases, non-zero exits, SCPI
errors, timeouts, cleanup warnings, and partial results in the redacted report;
use `-DebugArtifacts` when raw failure evidence is needed.

Passing artifacts are candidate evidence only. They do not automatically
promote product support, and the hidden validation mode does not update public
support metadata. Promotion requires maintainer review followed by an explicit
`transport_pending` or `feature_pending` metadata and public-documentation
decision for the exact transport/backend scope. Normal CLI, WebUI, and direct
Core starts remain product-gated until that work is accepted.

## Safety and Privacy

Instrument-affecting changes need explicit review before changing SCPI
behavior, VISA timeout, trigger wait strategy, instrument setup, current
terminal behavior, range behavior, cleanup, or release/local behavior. Preserve
the documented worker and cleanup safety boundaries unless the requested change
specifically authorizes them.

Keep live runs bounded and explicitly opted in. Prefer simulator or fake-
instrument tests for command generation, validation, trigger routing, and error
paths. Do not commit generated binary validation artifacts; attach them through
the pull-request process when review needs them.

## Pull Request Checklist

- [ ] Scope is focused and unrelated refactors are excluded.
- [ ] Relevant no-hardware tests were added or updated, and focused tests pass.
- [ ] The full no-hardware suite was run, or the reason it was not run is documented.
- [ ] Public contracts and safety behavior are unchanged, or the change is documented.
- [ ] No real VISA resource, complete serial number, private lab address, or personal path was committed.
- [ ] Live validation is attached when the change affects live behavior.
- [ ] Only the wrapper `shareable/` reports were attached; any debug `private/` data stayed local.
- [ ] Shareable evidence was checked for redacted resources, IDNs, serials, addresses, paths, values, and trigger metadata.
- [ ] Existing wrapper targets and cases were used where available.
- [ ] New model or workflow contributions extend the maintained wrapper when repeatable validation is appropriate.
- [ ] Direct hidden CLI validation was used only as bounded bootstrap validation for a target or case not yet supported by the wrapper.
- [ ] Live artifacts identify revision, model, transport, backend, suite/cases, results, errors, and cleanup.
- [ ] Passing validation is not described as automatic support promotion.
- [ ] English and Traditional Chinese documentation are semantically aligned and
      updated together where required.
