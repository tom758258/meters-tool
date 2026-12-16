# CLI Integration

This document is for maintainers of the CLI adapter. Shared Core contracts live
in `docs/core/integration.md`; user-facing command usage lives in
`docs/cli/README.md`; shared and Meters JSON/JSONL schema details live in
root `docs/contracts/`.

This is documentation-only. It does not change runtime behavior, SCPI, VISA,
trigger handling, cleanup order, JSON schema, or public API.

## Adapter Role

`meters_tool_cli` owns command-line adapter concerns:

- `argparse` parser setup and help text.
- Legacy CLI alias normalization.
- CLI text, JSON, and JSONL formatting.
- Dry-run plan presentation.
- Process exit-code mapping.
- Terminal signal handling, Ctrl+C, Ctrl+Break, and local `q` polling.
- Client, diagnostic, offline, and local-guide commands (see the command
  ownership table below).

Command ownership (all ten subcommands):

| Command | Category | Notes |
| --- | --- | --- |
| `start-trigger-record` | Acquisition | The only `StartRequest` workflow; live, dry-run, and simulate. |
| `send-command`, `stop`, `status`, `wait-ready` | HTTP client | Talk to the running worker's local control endpoint. |
| `list-resources`, `read-errors` | VISA diagnostic | Discovery/verification and SCPI Error Queue reads. |
| `capabilities`, `manifest` | Offline query | No instrument or runtime I/O. |
| `user-guide` | Local guide | Opens the bundled offline guide; no instrument I/O. |

Core owns shared validation, dry-run plan construction, runtime orchestration,
typed events/results, and cleanup sequencing. See
`docs/core/integration.md` for that boundary. The CLI package owns the
adapter runtime, argparse mapping, JSON/JSONL adaptation, wrapper scripts,
scripts, and tests. Root package metadata is shared by Core, CLI, and WebUI.
It no longer supports old root-level Core module import paths.

## Namespace To StartRequest

`argparse.Namespace` exists only in the CLI layer. Before calling Core start
validation, dry-run planning, or non-dry-run runtime orchestration, the CLI
must convert parsed arguments into `StartRequest`.

`--model` / `--instrument-model` remains free text at the argparse boundary.
The parser must not use supported-model `choices`; unknown values such as
`BADMODEL` are accepted by argparse and then rejected by Core profile
validation with the supported models listed. This keeps model aliases and
support policy centralized in Core.

Model handling by mode:

- Live starts: omitted `--model` means Core resolves the profile from
  `*IDN?`. Supplying `--model` is only an expected-model guard: a mismatch
  between the selected model and connected IDN fails before
  `run_start_session(...)`, and the selected model must never override the
  IDN-selected profile.
- `--dry-run` and `--simulate`: the selected model chooses the
  planning/simulator profile. An omitted model is accepted only for
  deterministic simulator resources such as `SIM::34460A` or `SIM::34461A`,
  and those modes must not perform VISA IDN preflight.

CLI-only fields such as output format, JSON aliases, terminal behavior, and
wrapper compatibility details should not be added to `StartRequest` unless they
are truly shared Core behavior.

`--csv PATH` and `--no-csv` are mutually exclusive CLI inputs. The adapter
rejects blank or whitespace-only `--csv` text as a validation error (exit
code `2`, including dry-run); it is not normalized to `None`. `--no-csv` maps
to `StartRequest.csv_enabled=False`, and an empty string is never used to
disable CSV. Core deliberately ignores a residual `csv` value when
`csv_enabled` is false so other adapters can retain a path in their local
state.

`--enable-hw-trigger` was removed from the CLI parser after the compatibility
period. Users must select simple external hardware triggering with
`--trigger-mode external`. Do not reintroduce this flag in Core models or
adapter contracts that do not parse CLI arguments.

## VISA Backend Selection

`--visa-library` and its alias `--backend` are CLI advanced backend
selectors for commands that directly open VISA resources. Omitting them keeps
the default system VISA runtime through `pyvisa.ResourceManager("@ivi")`. Passing a
value such as `@py` changes only PyVISA resource-manager creation; it must not
change SCPI setup, trigger behavior, cleanup order, CSV schema, JSON/JSONL
contracts, model validation, or the support policy gate.

pyvisa-py is a default dependency and is bundled in the Windows executables. Exact live support remains a Core-owned support
policy decision and is documented in `docs/core/supported-models.md`.
Unsupported model, transport, backend, or feature combinations fail closed and
must not be opened by selector-only changes.

WebUI and Desktop expose System VISA and `@py` under the same Core support
policy. CLI retains its existing selector syntax. An omitted CLI selector now
explicitly requires `@ivi`: missing System VISA fails rather than silently using
`@py`, and `PYVISA_LIBRARY` cannot override this default.

## Live Validation Harness Boundary

`scripts/live-cli-check.ps1` is a validation harness, not a normal product
usage interface.

- It may pass the hidden `--validation-allow-pending-live-support` flag to
  `start-trigger-record` so Core can execute explicitly registered
  `transport_pending` connection scopes and `feature_pending` measurement or
  trigger-mode entries and record validation results.
- The flag is intentionally hidden from normal CLI help and must not be
  documented as a general `--force` option.
- Missing connection/feature metadata is not pending and remains rejected.

Use `-VisaLibrary "@py"` or `-Backend "@py"` to validate the optional
pyvisa-py backend. The wrapper also accepts `-visa-library "@py"` as a
convenience alias matching the CLI option name. When omitted, the wrapper uses
system VISA and records `visa_library`/`backend` as `system_visa`. If wrapper
output says `VISA library/backend: system_visa`, that run is not an `@py`
validation artifact.

Normal CLI starts remain in product support-policy mode:

- Non-Product-open scopes continue to reject when users call
  `meters-tool start-trigger-record` directly.
- Validation mode does not bypass Core support policy or model/profile hard
  limits; unsupported or missing scopes fail closed.
- Validation may only exercise explicitly registered pending entries under
  the documented validation policy.

The exact current Product-open and pending support matrix lives in
`docs/core/supported-models.md`. Changing a pending entry to
`live_validated_full_suite` is an explicit support metadata and documentation
change, not an automatic result of validation mode.

## Dry-Run Formatting

Core returns a neutral `StartPlan` from `build_start_plan(...)`. The CLI may
format that plan as human text or JSONL dry-run output.

Adapter compatibility fields in CLI output are CLI schema fields, not Core
schema fields. For example, CLI dry-run JSON keeps `measurement_cli_name` for
wrapper compatibility while Core `StartPlan` uses `measurement_name`.
`measurement_cli_name` is not Core schema.

The start dry-run payload also exposes `csv_enabled` and nullable `csv_path`.
`dry_run_writes_csv` remains false because the preview itself never writes;
`csv_enabled` describes what the corresponding non-dry-run session would do.

Do not move CLI output-only fields such as `status_format` or
`measurement_cli_name` into Core plan models.

## Runtime Mapping

Core emits typed `StartRunEvent` objects and returns `StartRunResult`. The CLI
adapter maps them to:

- human-readable status lines in text mode;
- one JSON object per line in `--status-format jsonl` or `--json` mode;
- process exit codes for success, validation errors, connection/runtime
  failures, and fatal acquisition failures.

The CLI JSON/JSONL schema remains the source of truth for command-line agents
and wrappers. See root `docs/contracts/meters-cli-jsonl-contract.md` and
`docs/contracts/meters-worker-contract.md`.

## Terminal Stop Handling

Terminal signal and keyboard stop handling are CLI concerns. The CLI injects
terminal controls into the Core runner; Core remains responsible for routing
stop into the acquisition engine and running cleanup in the documented order.

Do not move terminal-specific behavior into other adapters. Adapter stop
routing should use Core control-plane APIs or adapter-owned job controllers.

## Client Commands

Every command except `start-trigger-record` is a CLI-side workflow, not a
Core `StartRequest` workflow; see the command ownership table under Adapter
Role for the full list and categories (HTTP client, VISA diagnostic, offline
query, and local guide). Their JSON contracts are documented in root
`docs/contracts/meters-cli-jsonl-contract.md` and
`docs/contracts/meters-worker-contract.md`.

Keep these commands adapter-shaped: validate client inputs, format text/JSON,
and avoid changing acquisition or VISA behavior as part of client command
maintenance.
