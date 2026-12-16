# Meters Tool CLI

## Quick navigation

- [CLI validation scripts](#cli-validation-scripts)
- [Command reference](#command-reference)
- [start-trigger-record options](#start-trigger-record-options)
- [Examples](#examples)
- [CSV output](#csv-output)
- [Troubleshooting](#troubleshooting)

## Documentation Set

- [CLI User Guide](USER_GUIDE.md) - operator workflow and common setting guidance.
- [CLI README](README.md) - detailed CLI reference and automation guide.
- [Supported Models](../core/supported-models.md) - current model and exact-scope support status.
- [Changelog](../../CHANGELOG.md) - release notes and version history.
- [CLI Integration](cli-integration.md) - CLI adapter maintenance boundary.
- [Common CLI JSON / JSONL Contract](../contracts/common-cli-jsonl-contract.md) - shared command-line JSON envelope rules.
- [Meters CLI JSON / JSONL Contract](../contracts/meters-cli-jsonl-contract.md) - Meters command-line JSON schema and alias rules.
- [Common Orchestrator Workflows](../contracts/common-orchestrator-workflows.md) - shared subprocess lifecycle guidance.
- [Meters Orchestrator Workflows](../contracts/meters-orchestrator-workflows.md) - Meters subprocess examples for agents and automation.
- [Meters Worker Contract](../contracts/meters-worker-contract.md) - Meters worker control plane, JSONL, and artifact contract for agents and orchestrators.

CLI-first Python logger for supported digital multimeters (the running
acquisition process is called the worker below), covering DC/AC
current, DC/AC voltage, DCV ratio, frequency, period, and 2-wire or 4-wire
resistance measurements over VISA.
By default, it records one CSV row per captured sample and supports software,
external hardware, immediate, and custom/buffered trigger workflows. CSV can
be disabled with `--no-csv`. Software timer capture is enabled with
`--timer-interval-s` as part of software mode.

Terminology: "live" means a real instrument is connected, the running
acquisition process is the worker, and the `*-custom` modes are the buffered
acquisition modes.

For normal operator workflows, start with the [CLI User Guide](USER_GUIDE.md).
This README keeps the detailed command reference, JSON/JSONL contracts, examples,
and CLI-specific behavior in one place.

## Bundled User Guide

Open the bundled offline CLI User Guide in the default browser. The bare
`meters-tool` form below assumes an installed environment where the console
script is on `PATH`; in a source checkout use
`.\.venv\Scripts\meters-tool.exe`, and in the extracted release folder use
`.\meters-tool.exe`:

```powershell
meters-tool user-guide
meters-tool user-guide --lang en
meters-tool user-guide --lang zh-TW
```

The default guide language is English. Use `--lang en` or `--lang zh-TW` to
select the guide language explicitly. The guide is bundled with the CLI and
does not require a network documentation site.

`meters-tool <command> --help` is the command and options reference, while
`meters-tool user-guide` opens the operator workflow guide.

`meters-tool` is the single-distribution baseline. Its package version is
`[project].version` in the root `pyproject.toml`. The CLI keeps its import
package, console command, JSON/JSONL contracts, wrapper scripts, and tests
while sharing that one version number with Core and WebUI. It
continues to expose Core measurement fields through the CLI:
`voltage-dc-ratio`, `frequency`, `period`, `--auto-zero once`,
`--ac-bandwidth-hz`, `--gate-time-s`, `--freq-period-timeout`, and
`--current-terminal`. Core start validation, dry-run planning, runtime
orchestration, public integration exports, and measurement naming remain
separated from adapter-only CLI concerns.

Python integrations should import shared APIs from `meters_tool_core` or
`meters_tool_core.*`. The old root-level Core module imports such as
`meters_tool.measurement` and `meters_tool.instrument` are no longer
supported.

## Current Scope

Implemented:

- VISA resource listing for USB and LAN resources discovered by PyVISA.
- DC current, DC voltage, DCV ratio, AC current, AC voltage, frequency, period,
  and 2-wire or 4-wire resistance measurement logging.
- Software trigger mode through a local HTTP endpoint.
- Local worker status endpoint through `GET /status`.
- Software timer capture as part of software trigger mode.
- External hardware trigger mode.
- Immediate capture mode.
- Bounded runs with `--max-samples`.
- Graceful stop through HTTP, Ctrl+C, Ctrl+Break, or `q`.
- Software trigger metadata persisted to full CSV (`--csv-format full`) as
  `trigger_metadata`, and present in JSONL `sample` events.
- UTC+8 timestamped CSV output by default, with explicit opt-out through
  `--no-csv`.
- Manual SCPI Error Queue diagnostics with `read-errors` on supported live
  connections, with simulation, dry-run, and standalone JSON output.
- Optional resource verification with `list-resources --verify`.
- Optional live-resource filtering with `list-resources --live-only`.
- Optional PyVISA library/backend selection for VISA-opening CLI commands in a
  development or installed Python environment through `--visa-library`, with
  `--backend` as an alias.
- Optional measurement controls: measurement type, Auto Range, manual range,
  DCV input impedance, Auto Zero including `once`, NPLC, AC bandwidth/filter,
  Frequency/Period gate time, Frequency timeout, current terminal selection, hardware
  trigger delay, hardware trigger slope, and VM Comp slope.
- When CSV is enabled, immediate CSV flush after every captured sample.

Important limitations:

- This project supports Keysight 34460A and 34461A Truevolt DMM logging. Live
  starts auto-detect the model from the connected instrument IDN when
  `--model` is omitted.
- Select `--model 34460A` when Start must require a 34460A IDN match. In live
  mode this is an expected-model guard only; it does not override the
  IDN-selected profile. In dry-run or simulate mode it selects the 34460A
  profile limits: no 10 A current range or current terminal selection, 1000
  readings of memory, and no base-profile external trigger modes.
- Select `--model 34461A` when Start must require a 34461A IDN match. Explicit
  live mismatches fail before setup SCPI. Model names are normalized and
  validated by Core profile logic; unknown models fail validation with the
  supported models listed.
- Live product support is feature-aware and exact-scope; see [Supported Models](../core/supported-models.md) for the exact model, transport, and feature support matrix. Missing feature metadata fails closed rather than inheriting support from another scope.
- The 34460A has a lower maximum reading rate than the 34461A, but the CLI does
  not actively control high-speed reading rate in this release.
- AC, Frequency, and Period modes expose the supported models' `3`, `20`, and
  `200` Hz bandwidth/filter settings through `--ac-bandwidth-hz` (both 34460A
  and 34461A profiles provide them). Before production use, run a low-risk
  live-resource smoke test with an operator-provided VISA resource and compare
  the CLI row to the connected model's front-panel reading.
- `--nplc` and `--auto-zero` are DC/resistance controls. AC current, AC
  voltage, Frequency, and Period accept only the neutral default `--nplc 1.0`;
  any other NPLC value is rejected because these modes do not write NPLC SCPI.
  They also do not write Auto Zero SCPI commands.
- Mixed software and hardware capture in the same run is not supported.
- Plain `list-resources` lists VISA resources returned by discovery and may
  include stale cached entries. Use `list-resources --verify` to open each
  resource, query `*IDN?`, and close the session without issuing cleanup
  commands. Use `list-resources --live-only` when you only want resources that
  answered.
  ASRL/RS-232 verification uses a short bounded open and query timeout so a
  stale serial entry does not block later USB or TCPIP resources.
- `immediate` mode can capture continuously and quickly. Use `--max-samples`
  unless you intentionally want a continuous run.

## Requirements

- Python 3.10 or newer.
- For System VISA, a runtime such as Keysight IO Libraries Suite or NI-VISA.
  The bundled PyVISA-py backend supports 34461A LAN/TCPIP without this runtime.
- A supported digital multimeter visible to VISA; see Supported Models for the
  currently supported models and connection scopes. The 34460A base profile
  does not assume optional LAN/LXI or external trigger support.

The CLI can select the included pyvisa-py backend with `--visa-library "@py"`
or `--backend "@py"`. It is installed by default and bundled in Windows CLI,
WebUI Launcher, and Desktop host. Only 34461A TCPIP is Product-open for `@py`;
see [Supported Models](../core/supported-models.md). Backend selection changes
resource-manager creation only. USB/`@py`, 34460A TCPIP, and `@bt` are not open.
The `psutil` and `zeroconf` dependencies are included for LAN resource discovery.
No extra USB drivers are included.

## Development

From PowerShell, change into the project directory, create or reuse the local
virtual environment, and synchronize the all-extras development environment as
described in the root [README Install](../../README.md#install) section:

```powershell
cd path\to\meters-tool
uv venv .venv
uv sync --all-extras --link-mode=copy
.\.venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider --ignore=tests\cli\test_cli_wrappers.py
```

For CI or strict lock validation, add `--locked` to the sync command. Normal
development follows the ordinary `uv sync` flow in the root README. If an
existing virtual environment is already synchronized but a console wrapper is
missing or project installation metadata needs to be rebuilt, use:

```powershell
uv sync --all-extras --link-mode=copy --reinstall-package meters-tool
```

This targeted reinstall is not needed for every development run and does not
require pip.

On Windows, if pytest encounters a temporary-directory permission issue, use
the repository-local `.tmp_tests` fallback described in the root README, for
example `--basetemp .tmp_tests\pytest_tmp`.

After installation, use the `meters-tool` console script for project
commands:

```powershell
.\.venv\Scripts\meters-tool.exe <command> [options]
```

`.venv\Scripts\meters-tool.exe` is generated by installation and is not a
tracked project file. If it is missing, first rerun the ordinary
`uv sync --all-extras --link-mode=copy` flow from the root [README Install](../../README.md#install).
If the wrapper is still missing after ordinary sync, force uv to reinstall only
the project package:

```powershell
uv sync --all-extras --link-mode=copy --reinstall-package meters-tool
```

This recreates the console wrapper without requiring pip. If PowerShell blocks
activation because of execution policy, keep using the explicit
`.venv\Scripts\...` commands shown in this guide.

The explicit module form is also supported as a development/fallback
alternative:

```powershell
.\.venv\Scripts\python.exe -m meters_tool_cli <command> [options]
```

Optional activation:

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation because of execution policy, use the explicit
`.\.venv\Scripts\python.exe` commands shown above.

## Windows Bundle Build

The installed `.venv\Scripts\meters-tool.exe` is a virtualenv console
wrapper. It is not a standalone executable for machines without the project
environment.

To build the shared Windows onedir bundle, use PyInstaller from the all-extras
development environment described in the root README. After the standard
`uv sync --all-extras --link-mode=copy`, run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_windows_bundle.ps1
```

The output is:

```text
dist\meters-tool\
  meters-tool.exe
  meters-tool-webui-launcher.exe
  meters-tool-webui-host.exe
  _internal\
```

Run no-hardware smoke checks after rebuilding:

```powershell
.\dist\meters-tool\meters-tool.exe --version
.\dist\meters-tool\meters-tool.exe --help
.\dist\meters-tool\meters-tool.exe list-resources --dry-run --json
.\dist\meters-tool\meters-tool.exe start-trigger-record --resource SIM::34461A --simulate --measurement voltage-dc --trigger-mode immediate --max-samples 1 --csv .tmp_tests\cli_exe_smoke.csv --status-format jsonl
```

PyInstaller writes generated files under local `build\` and `dist\`
directories. The maintained bundle definition is
`scripts\meters-tool-windows.spec`.

## Build Scripts

Build scripts:

| Script | Purpose |
| --- | --- |
| `scripts\build_windows_bundle.ps1` | Build the shared Windows onedir CLI, WebUI Launcher, and private Desktop host bundle. |
| `scripts\build_desktop.ps1` | Build the shared Windows onedir bundle plus the Electron Desktop directory. |
| `scripts\release-acceptance.ps1` | Run the formal no-hardware Release Acceptance checks (full suite, release build, artifact and packaged smoke checks) on a clean, committed tree; maintainer-run before a formal release, not part of an ordinary build. |
| `scripts\build_release.ps1` | Assemble the Windows bundle ZIP, wheel, sdist, and checksums. |

## CLI Validation Scripts

The repository includes two maintained PowerShell entry points for CLI
validation:

- `scripts\preflight-cli.ps1` performs no-hardware CLI validation with dry-run,
  simulator, local-control-client, resource-discovery contract, and mocked
  pytest checks.
- `scripts\live-cli-check.ps1` is the operator-run real-instrument validation
  wrapper. It requires an explicit target, connection type, and VISA resource
  and never scans for or guesses a resource.

### CLI Preflight

Run the preflight before real-instrument validation:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\preflight-cli.ps1
```

The default target is `all`, so the preflight validates all registered CLI
validation targets. To validate one model only:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\preflight-cli.ps1 `
  -Target keysight-34461a
```

List the accepted target IDs:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\preflight-cli.ps1 `
  -ListTargets
```

The current target IDs are:

```text
keysight-34461a
keysight-34460a
```

Preflight artifacts default to `.tmp_tests\cli_preflight`. A custom
`-OutputRoot` may be supplied, but it must remain under `.tmp_tests`.

Both validation wrappers accept `-DebugArtifacts`:

- By default, ordinary command stdout/stderr is parsed in memory, only files
  needed for validation are written temporarily, and each validation run
  retains only redacted `shareable/report.json` and `shareable/summary.md`.
  `preflight-cli.ps1 -Target all` retains these two reports separately for
  each model.
- `-DebugArtifacts` retains the original detailed local artifacts instead.
- If shareable report creation fails, the run fails closed and retains only a
  redacted `private/error-summary.md`.

The release-acceptance workflow and hardware safety behavior are unchanged.

Preflight does not require a physical instrument. It exercises CLI dry-run and
simulator paths, software-trigger client dry-runs, `list-resources` dry-run
contracts, and mocked CLI resource-discovery tests. Each target produces
`report.json` and `summary.md` artifacts under the selected preflight output
root.

### Live CLI Validation

Before using the live wrapper, copy the exact VISA resource selected by the
operator into the PowerShell documentation variable used by the other examples:

```powershell
$env:METER_RESOURCE = "USB0::...::INSTR"
```

`METER_RESOURCE` is only a convenient PowerShell variable. The validation
wrapper does not discover or read it automatically; pass its value explicitly
with `-Resource "$env:METER_RESOURCE"`.

Start with a plan-only run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\live-cli-check.ps1 `
  -Target keysight-34461a `
  -Connection usb `
  -Resource "$env:METER_RESOURCE" `
  -Suite minimal `
  -PlanOnly
```

`-PlanOnly` generates and validates the suite's CLI dry-run plans without
opening the VISA resource. Plan-only is the validation wrapper's name for
this preview; the underlying CLI preview is `--dry-run`. An explicit `-Resource` is still required so the
planned command and artifacts represent the intended connection. Preflight
still runs by default in plan-only mode.

To generate only the live plans when preflight has already been run separately,
`-SkipPreflight` may be used with `-PlanOnly`:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\live-cli-check.ps1 `
  -Target keysight-34461a `
  -Connection usb `
  -Resource "$env:METER_RESOURCE" `
  -Suite minimal `
  -PlanOnly `
  -SkipPreflight
```

`-SkipPreflight` is intentionally rejected for a real live run.

Before starting real live validation, ensure that no other Meters CLI, WebUI,
worker, test process, or external VISA application is actively using the same
physical instrument. Independent concurrent clients can interfere with SCPI
command/response ordering or instrument state. This is an operator prerequisite;
Meters Tool does not enforce it with an automatic lock.

After reviewing the plan, run the real minimal suite by removing `-PlanOnly`:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\live-cli-check.ps1 `
  -Target keysight-34461a `
  -Connection usb `
  -Resource "$env:METER_RESOURCE" `
  -Suite minimal
```

A live run first performs preflight and generates the suite dry-run plans. It
then prints the possible instrument state changes and requires an interactive
Enter confirmation before any live acquisition is executed. Redirected stdin
cannot approve a live run.

Supported parameters:

- `-Target` (aliases: `-Model`, `-Profile`): `keysight-34461a` or
  `keysight-34460a`.
- `-Connection` (alias: `-Transport`): `usb` or `local` for the USB/local
  connection class; `lan` or `network` for the LAN/network connection class.
- `-Resource`: the exact operator-selected VISA resource. It is mandatory even
  in plan-only mode.
- `-VisaLibrary` (aliases: `-Backend`, `-visa-library`): optional PyVISA
  library/backend selector such as `@py`. Omit it to use System VISA.
- `-Suite`: `minimal`, `basic`, `frequency-period`, `external`, `finite-custom`,
  `infinite-custom`, `overflow`, `worker-streaming`, or `full`. The former `stream`
  name is rejected; it has no compatibility alias.
- `-PlanOnly`: validate and write dry-run plans without opening VISA.
- `-SkipPreflight`: skip the separate preflight only in `-PlanOnly` mode.
- `-DebugArtifacts`: retain the original detailed local artifacts instead of
  only the redacted shareable reports.

Suite coverage matrix (case counts are shown as 34460A / 34461A):

| Suite | Cases | Coverage | Included in `full` | Completion and risks |
| --- | --- | --- | --- | --- |
| `minimal` | 1 / 1 | Immediate DC current | Equivalent case in `basic` | Natural completion after one sample |
| `basic` | 10 / 10 | Immediate DC/AC current and voltage, 2-wire/4-wire resistance; software trigger/timer; immediate/software Custom | Yes | Bounded natural completion; measurement setup changes |
| `frequency-period` | 2 / 2 | Immediate Frequency and Period, including isolated SCPI diagnostics before the CLI cases | Yes | Bounded natural completion; diagnostic sessions use the same explicit resource |
| `external` | Unsupported / 2 | Simple and Custom external trigger | 34461A only | Natural completion; operator supplies trigger edges |
| `finite-custom` | 4 / 6 | Finite IMM/BUS/EXT Custom, monitoring alone and Stop on overflow | Yes | Natural completion and final drain; no intentional overflow |
| `infinite-custom` | 4 / 6 | Infinite Custom, continuous drain, monitoring alone and Stop on overflow | No | Planned HTTP Stop and final drain; infinite count requires the CLI overflow-risk acknowledgement |
| `overflow` | 8 / 12 | Finite/infinite Custom, monitoring alone and Stop on overflow | No | Intentional reading-memory overflow; overflow stop or planned Stop |
| `worker-streaming` | 7 / 10 | `--streaming --json` lifecycle, trigger gates, finite and infinite Custom | No | Natural completion or planned HTTP Stop; external cases need operator input |
| `full` | 16 / 20 | Basic + Frequency/Period + applicable External + Finite Custom | Aggregate | Uses the component cases and their completion rules |

Custom cases use DC current. IMM/BUS are included on both models; EXT is included
only on 34461A. `infinite-custom` preserves the former `stream` acquisition,
monitoring, Stop and cleanup behavior and does not enable `--streaming`.
Its scheduled Stop is separate from the watchdog: reaching the watchdog fails
the case and cannot count as a successful planned Stop.

Selecting `-Suite overflow` explicitly selects intentional overflow testing; no
additional script opt-in flag is required. The warning and interactive Enter
confirmation remain mandatory, and redirected stdin cannot approve a live run.
The CLI/Core `--allow-buffer-overflow-risk` safety acknowledgement is retained.
Overflow cases use a large batch at `0.02` NPLC with one-reading drains to provoke
overflow. Stop-on-overflow cases have a 60-second watchdog; monitor-only cases
schedule Stop after 30 seconds and must observe overflow and continued drain
before Stop. Missing either observation fails the case. Confirmed overflow
requires exit `3`, `ok=false`, and `data_integrity=incomplete`; the bounded final
drain result is recorded even if incomplete.

#### Worker Streaming validation

Use the same entry point with `-Suite worker-streaming`; add `-PlanOnly` to
inspect the plan without opening VISA. Cases use explicit CSV output for the
existing JSONL/CSV correlation checks. Both models cover immediate acquisition,
software trigger, software timer, and finite/infinite immediate/software Custom.
34461A adds simple external trigger and finite/infinite external Custom. Custom
Streaming cases use monitoring alone; this suite does not deliberately induce
overflow or repeat the full measurement matrix.

##### Event ordering and trigger admission

The harness reads JSONL while the worker runs. Ready is not Active. The first
software trigger and the external-trigger prompt are gated by observed Active
and a correlated HTTP status response without a known failure or stopping state.
The external prompt states the required edge count; wait for that prompt before
applying the first edge. Software Timer is scheduled by the existing runtime;
the harness verifies its Active-before-Sample output without sending a manual
trigger. A separate Waiting event is optional. Ordered JSONL must progress to
Ended, with samples only during Active and a matching Summary. HTTP and JSONL
snapshots are not atomic, so identical instantaneous states are not required.
Fast finite cases may finish before HTTP status can be queried; HTTP correlation
is required for cases using harness triggers or planned Stop.

##### Planned Stop and final results

Infinite Custom uses planned Stop 3 seconds after observed Active for IMM/BUS,
and 10 seconds for EXT. Required samples, final drain, data integrity, run IDs,
CSV counts and exit code must match the case. After Summary the harness continues
to drain output through EOF and waits for process exit. It records cleanup
messages without treating them as proof that instrument close succeeded.

##### Deadlines and failure handling

- Active has a 15-second deadline.
- The run watchdog is 45 seconds, or 60 seconds for simple external
  acquisition.
- HTTP clients use a 1-second request timeout and a 5-second process deadline.
- On a failure or deadline, the harness requests HTTP Stop, allows a 10-second
  grace period, and may terminate the worker if necessary. Output draining is
  also bounded.
- Forced termination always fails and marks cleanup unconfirmed; subsequent
  cases stop and the operator must check the instrument before continuing.
- Missing triggers, terminal events or cleanup evidence cannot pass.

##### Excluded and unverified observations

The nondeterministic live Stop Before Active race is excluded from this suite
and reported as `not_run`. No-hardware tests check the harness's acceptance of a
zero-sample Ended/Summary/normal-exit outcome without Active. There are no race
retries, artificial runtime delays or debug hooks.

The report also lists observations outside the suite: raw `STAT:OPER:COND?`
replies need a non-interfering instrument trace; exact query/trigger overlap and
query latency need correlated timestamps; observation-query timeouts need a
separately authorized bounded fault validation. JSONL Active alone proves none
of these. No extra VISA session is opened to obtain them. `report.json` and
`summary.md` retain these unverified items and list cases not run after an early
failure; default privacy and artifact retention remain unchanged.

Results apply only to the selected model, connection, backend and exact options.
PlanOnly, simulator and synthetic checks do not establish real-instrument
validation or promote product support.

For LAN validation, first set `METER_RESOURCE` to the exact operator-selected
LAN VISA resource:

```powershell
$env:METER_RESOURCE = "TCPIP0::...::hislip0::INSTR"
```

Then use the same explicit-resource pattern:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\live-cli-check.ps1 `
  -Target keysight-34461a `
  -Connection lan `
  -Resource "$env:METER_RESOURCE" `
  -Suite minimal
```

For an installed optional backend such as pyvisa-py, pass the backend selector
explicitly:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\live-cli-check.ps1 `
  -Target keysight-34461a `
  -Connection lan `
  -Resource "$env:METER_RESOURCE" `
  -VisaLibrary "@py" `
  -Suite minimal
```

Live-validation output is written below:

```text
.tmp_tests\cli_live\<target>\<connection>\<suite>\<timestamp>\
```

Each run keeps private raw validation material separately from a shareable
artifact set and prints the shareable summary path when it finishes. The
validation report records the target, connection, backend, suite, package
version, Git HEAD, dry-run plans, executed cases, and result status.

A successful live validation run is validation evidence only. Running
`live-cli-check.ps1` does not by itself promote a pending support entry to
Product-open or otherwise change the supported-model matrix; support metadata
and documentation changes remain explicit project changes.

## Basic Workflow

For a guided operator path with common setting explanations, use the
[CLI User Guide](USER_GUIDE.md). The short reference flow is:

1. List VISA resources.
2. Choose a resource string.
3. Start `start-trigger-record` in one terminal.
4. Send triggers, wait for external trigger edges, or use immediate mode.
5. Stop with `stop`, Ctrl+C, Ctrl+Break, `q`, or `--max-samples`.
6. Inspect the default CSV output, or consume JSONL `sample` events when using
   `--no-csv --status-format jsonl` (or `--json`); `--no-csv` alone does not
   enable JSONL.

### 34460A Profile Examples

Use the 34460A expected-model guard when live-starting a 34460A. The same
`--model` value selects the 34460A profile for dry-run and simulator planning:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --model 34460A `
  --resource "$env:METER_RESOURCE" `
  --trigger-mode immediate `
  --measurement voltage-dc `
  --max-samples 1
```

For 34460A custom modes, expected readings above its 1000-reading memory limit
require `--allow-buffer-overflow-risk`:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --model 34460A `
  --resource "$env:METER_RESOURCE" `
  --trigger-mode immediate-custom `
  --measurement voltage-dc `
  --trigger-count 2 `
  --sample-count 1000 `
  --allow-buffer-overflow-risk
```

This flag only accepts the risk of `trigger_count * sample_count` exceeding
reading memory. It does not allow 10 A current range, `current_terminal=10`,
unsupported trigger modes, or `--buffer-drain-size` above the selected profile
reading memory.

### Optional Backends In Installed Python Environments

By default, `meters-tool` uses `pyvisa.ResourceManager("@ivi")` and therefore the
system VISA runtime, such as Keysight IO Libraries Suite or NI-VISA.

In a source checkout, virtual environment, or installed Python environment,
the CLI can pass an optional selector when its backend is installed and
loadable. Live acquisition separately requires an exact registered
Product-open support scope (see [Supported Models](../core/supported-models.md)).
Installing a backend package alone does not enable `start-trigger-record`.
Pass `--visa-library "@py"` to CLI commands that open VISA resources:

```powershell
uv run meters-tool list-resources --visa-library "@py" --verify

uv run meters-tool start-trigger-record `
  --model 34461A `
  --visa-library "@py" `
  --resource "$env:METER_RESOURCE" `
  --trigger-mode immediate `
  --measurement voltage-dc `
  --max-samples 1
```

`--backend "@py"` is accepted as an alias for `--visa-library "@py"`. This
option selects the bundled backend in source, installed, and Windows packaged
environments. WebUI and Desktop provide the same choice in Device options.
System VISA remains the default and explicitly requires `@ivi`; it does not
fall back to `@py` or honor a different `PYVISA_LIBRARY` backend. Exact
Product-open scopes remain defined by [Supported Models](../core/supported-models.md).

## Command Reference

Use the installed console script:

```powershell
.\.venv\Scripts\meters-tool.exe <command> [options]
```

The module form remains an explicit development/fallback alternative:

```powershell
.\.venv\Scripts\python.exe -m meters_tool_cli <command> [options]
```

| Command | Purpose | Typical use |
| --- | --- | --- |
| `capabilities` | Print Core-owned instrument capabilities and Product support metadata without instrument I/O. | Let scripts inspect profiles, measurements, trigger modes, limits, and exact support scopes before constructing a request. |
| `manifest` | Print the static tool manifest with tool identity and worker protocol compatibility without instrument or runtime I/O. | Let orchestrators introspect `tool_id`, `tool_version`, and supported worker schema versions before launching a worker. |
| `list-resources` | Print VISA resources discovered by PyVISA. | Find the USB or LAN resource string. Add `--verify` to query `*IDN?`; add `--live-only` to hide stale cached resources; add `--dry-run` to preview discovery actions without touching VISA. |
| `read-errors` | Read and consume SCPI Error Queue entries. | Diagnose SCPI or instrument errors after stopping acquisition; use `--simulate` or `--dry-run` for offline checks. |
| `start-trigger-record` | Run an acquisition: live instrument recording, dry-run planning, or simulation, with CSV output unless disabled or streaming. | Main logging command. |
| `send-command` | POST one `software_trigger` command to the local command endpoint. | Used with `--trigger-mode software` and `--trigger-mode software-custom`. |
| `stop` | POST a graceful stop request to the local stop endpoint. | Stop a running worker from another terminal. |
| `status` | GET the local status endpoint and normalize the worker status. | Check worker health and correlate `run_id` without mutating state. |
| `wait-ready` | Poll the local status endpoint until the worker control plane is reachable. | Orchestrator readiness gate before trigger/stop/status calls. |
| `user-guide` | Open the bundled offline CLI user guide in the default browser. | Operator workflow guidance without a network documentation site. |

Root options:

| Option | Description |
| --- | --- |
| `--version` | Print `meters-tool <package-version>` and exit without requiring a subcommand. |

`capabilities` options:

| Option | Default | Description |
| --- | --- | --- |
| `--model MODEL`, `--instrument-model MODEL` | Core fallback profile | Select an offline capability profile through Core model resolution. This performs no live detection and does not override a later live run's detected model. |
| `--format text\|json` | `text` | Output a concise human summary or one machine-readable capability object. |
| `--json` | Off | Alias for `--format json`. |

`manifest` options:

| Option | Default | Description |
| --- | --- | --- |
| `--format text\|json` | `text` | Output a concise human summary or one machine-readable manifest object. |
| `--json` | Off | Alias for `--format json`. |

`manifest --json` emits one `event: tool_manifest` object and exits `0`. It
performs no VISA I/O, starts no runtime session or HTTP server, creates no
files, and changes no configuration. It describes the tool itself, not
instrument capabilities; see `capabilities` for model/feature discovery.

```json
{
  "event": "tool_manifest",
  "schema_version": 2,
  "tool_id": "meters",
  "tool_version": "4.0.0",
  "worker_protocol": {
    "compatibility_policy": "v3-only",
    "schema_versions": [3]
  },
  "execution": {"model": "run_bound", "context_binding": "startup"},
  "features": {
    "common.streaming": {"contract_version": 1, "lifecycles": ["run_bound"]}
  },
  "commands": {"software_trigger": {"kind": "control"}}
}
```

The `worker_protocol` field declares Worker schema `3` with `v3-only`
compatibility under Common Contract revision `3.0`. Meters Tool `4.0.0` replaces
the `3.1.2` Worker v2-only contract without v2 fallback or version negotiation;
existing integrations must upgrade their Worker requests and response parsing
before using this release. `execution`, `features`, and `commands` describe the
startup-bound, run-bound Worker and its optional Streaming capability.

Manifest schema remains `2`. Independent CLI single-response JSON and dry-run
previews remain schema `2`; runtime Worker JSONL and direct Worker HTTP use
schema `3`. `status` and `wait-ready` expose the inner Worker version as
`worker_schema_version`. See the [Meters Worker Contract](../contracts/meters-worker-contract.md)
for the Worker fields and compatibility requirements.

`list-resources` options:

| Option | Description |
| --- | --- |
| none | Print raw VISA resources returned by PyVISA (may include stale cached resources). |
| `--verify` | Open each discovered resource, query `*IDN?`, then close the session and resource manager. |
| `--live-only` | Verify resources and print only rows that answered; implies `--verify`. |
| `--dry-run` | Print the resource-discovery contract and exit 0 without touching VISA. |
| `--visa-library TEXT`, `--backend TEXT` | Optional installed-environment PyVISA library/backend argument, such as `@py`. |
| `--serial-read-termination VALUE` | ASRL-only discovery/verification setting: `CRLF`, `LF`, `CR`, or `NONE`. |
| `--serial-write-termination VALUE` | ASRL-only discovery/verification setting: `CRLF`, `LF`, `CR`, or `NONE`. |
| `--format json` | Emit one JSON object for scripts; can combine with `--verify` or `--live-only`. |
| `--json` | Alias for `--format json`. |

Notes:

- Plain `list-resources` does not open resources or run release-to-local
  cleanup. Verification likewise performs no acquisition cleanup and sends no
  release-to-local SCPI; it only queries `*IDN?` and closes each session and
  the resource manager.
- Text verification output marks rows as `live` or `stale`; JSON output
  includes `live`, `status`, and `detail`. `--live-only` suppresses stale
  rows, still continues after an ASRL stale timeout, and prints
  `no live VISA resources found` in text mode when nothing answers.
- ASRL/RS-232 checks use a short bounded timeout. The serial termination
  options map to the PyVISA session `read_termination` / `write_termination`
  before querying `*IDN?`; they are not acquisition settings.
- `--dry-run` creates no VISA resource manager, lists and opens no resources,
  queries no `*IDN?`, and runs no release/local cleanup. It can be combined
  with `--verify`, `--live-only`, and `--json`.
- The backend package named by `--visa-library` must be installed and
  loadable. Omit it to use the system default VISA runtime through
  `pyvisa.ResourceManager("@ivi")`.

`read-errors` options:

> Warning: live `read-errors` consumes SCPI Error Queue entries. Stop any
> measurement, ensure exclusive control of the instrument, and do not run it
> alongside an acquisition or another live session.

| Option | Default | Description |
| --- | --- | --- |
| `--resource RESOURCE` | unset | Explicit VISA resource, required for live diagnostics. Offline modes can use a model-specific simulator resource instead of `--model`. |
| `--model MODEL` | unset | Expected live model (a mismatch with detected IDN is rejected), or model for simulation/dry-run. Offline modes require a supported model or model-specific simulator resource. |
| `--max-reads N` | `20` | Positive integer; maximum number of `SYST:ERR?` queries, including any terminating zero-code reply. |
| `--visa-library TEXT`, `--backend TEXT` | System VISA | Select the VISA backend; no automatic fallback. Live diagnostics require a supported model/transport/backend connection. |
| `--simulate` | Off | Read a simulated queue without physical VISA I/O. |
| `--dry-run` | Off | Preview diagnostic queries without VISA I/O or consuming entries. Mutually exclusive with `--simulate`. |
| `--format text\|json` | `text` | Human-readable summary or one structured JSON response. |
| `--json` | Off | Alias for `--format json`. |

Live `read-errors` uses a dedicated session with an explicit resource,
detects the model with `*IDN?`, checks the Core Product connection policy,
and reads up to `--max-reads` replies. Each `SYST:ERR?` query removes a
queued error; no `*CLS` or `*RST` is sent. Reading stops at the first
zero-code reply (No error) or the read limit; a nonzero reply at the limit
does not confirm that the queue is empty. See
[Supported Models](../core/supported-models.md) for connection restrictions;
this command does not expand Product support.

`send-command` options:

| Option | Default | Description |
| --- | --- | --- |
| `--port N` | `8765` | Local command endpoint port. Supported range: `1` to `65535`. |
| `--timeout-ms N` | `3000` | HTTP client timeout in milliseconds. Supported range: `100` to `600000`. |
| `--command NAME` | `software_trigger` | Meters command name. This revision supports only `software_trigger`. |
| `--arguments-json JSON` | `{}` | Complete JSON command arguments object; `{"metadata":{...}}` attaches trigger metadata (JSONL `sample` events, and full CSV `trigger_metadata` with `--csv-format full`). |
| `--job-id TEXT` | unset | Optional client-generated job id echoed by the command envelope only. |
| `--format text\|json` | `text` | Response output format. `json` emits one structured object for agent callers. |
| `--json` | Off | Alias for `--format json`. |
| `--dry-run` | Off | Preview the request locally without sending HTTP. |

Invalid `--arguments-json` JSON, non-object metadata, and other command
validation failures are rejected before the request is sent.

`stop` options:

| Option | Default | Description |
| --- | --- | --- |
| `--port N` | `8765` | Local stop endpoint port. Supported range: `1` to `65535`. |
| `--timeout-ms N` | `3000` | HTTP client timeout in milliseconds. Supported range: `100` to `600000`. |
| `--format text\|json` | `text` | Response output format. `json` emits one structured object for agent callers. |
| `--json` | Off | Alias for `--format json`. |
| `--dry-run` | Off | Preview the request locally without sending HTTP. |

`status` options:

| Option | Default | Description |
| --- | --- | --- |
| `--port N` | `8765` | Local status endpoint port. Supported range: `1` to `65535`. |
| `--timeout-ms N` | `3000` | HTTP client timeout in milliseconds. Supported range: `100` to `600000`. |
| `--format text\|json` | `text` | Response output format. `json` emits one normalized status object. |
| `--json` | Off | Alias for `--format json`. |
| `--dry-run` | Off | Preview the non-mutating GET request locally without sending HTTP. |

`wait-ready` options:

| Option | Default | Description |
| --- | --- | --- |
| `--port N` | `8765` | Local status endpoint port. Supported range: `1` to `65535`. |
| `--timeout-ms N` | `10000` | Overall readiness deadline in milliseconds. Supported range: `100` to `600000`. |
| `--format text\|json` | `text` | Response output format. `json` emits normalized status plus readiness timing fields. |
| `--json` | Off | Alias for `--format json`. |

`user-guide` options:

| Option | Default | Description |
| --- | --- | --- |
| `--lang en\|zh-TW` | `en` | Bundled guide language to open in the default browser. |

## Trigger Modes

| Mode | How capture starts | Read path | Full CSV `trigger_source` | Notes |
| --- | --- | --- | --- | --- |
| `software` | `send-command` posts to the local HTTP endpoint, or `--timer-interval-s` creates automatic timed software events. | `READ?` | `software` or `timer` | Default when `--trigger-mode` is omitted. The timed software path uses fixed-delay spacing after each capture attempt. |
| `external` | The instrument receives an external hardware trigger edge. | `FETC?` | `hardware` | Use `--trigger-mode external`. |
| `immediate` | The worker captures without waiting for a trigger event. | `READ?` | `immediate` | Use `--max-samples` for bounded runs. |
| `immediate-custom` | The instrument runs an explicit immediate trigger/sample sequence and stores readings in memory. | `INIT` + `DATA:POINts?` / `DATA:REMove?` | `immediate-custom` | Requires `--sample-count` and either `--trigger-count` or `--trigger-count-infinite`; `--max-samples` is not valid. |
| `software-custom` | The instrument is armed for bus triggers; each accepted `send-command` sends `*TRG`. | `INIT` + `*TRG` + `DATA:POINts?` / `DATA:REMove?` | `software-custom` | Requires `--sample-count` and either `--trigger-count` or `--trigger-count-infinite`; `--max-samples` and `--timer-interval-s` are not valid. |
| `external-custom` | The instrument is armed for external trigger edges and stores readings in memory. | `INIT` + external edge + `DATA:POINts?` / `DATA:REMove?` | `external-custom` | Requires `--sample-count` and either `--trigger-count` or `--trigger-count-infinite`; `--max-samples` and `--timer-interval-s` are not valid. |

In `external` mode, accidental software triggers are ignored and should not
break the hardware-trigger flow. In `immediate` mode, software triggers are also
ignored.

When `--timer-interval-s` is active, ordinary `send-command` requests are
ignored while `stop` still stops the run. The first timer sample is captured
when recording starts; each later timer sample waits at least the configured
interval after the previous capture attempt finishes. This is a simple
software-mode acquisition path, so `--max-samples` is valid and stops the run
after that many successful timed samples.

## `start-trigger-record` Options

### Connection and session

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `--resource RESOURCE` | Yes | None | VISA resource string, for example USB or TCPIP HiSLIP. |
| `--model MODEL`, `--instrument-model MODEL` | No | auto for live; required for non-deterministic dry-run/simulate | Expected-model guard for live runs; planning profile selector for dry-run/simulate. |
| `--visa-library TEXT`, `--backend TEXT` | No | system default | Optional installed-environment PyVISA library/backend argument, such as `@py`. |
| `--timeout-ms N` | No | `5000` | VISA session timeout in milliseconds. Supported range: `100` to `600000`. |

`--model` accepts a canonical model token or registered stable model ID; Core
profile logic normalizes and validates values such as `34460A`, `34461A`,
`keysight-34460a`, and `keysight-34461a`. The `--visa-library` backend package
must be installed and loadable; dry-run and simulator runs accept the option
but do not open VISA.

### Measurement settings

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `--measurement current-dc\|voltage-dc\|voltage-dc-ratio\|current-ac\|voltage-ac\|frequency\|period\|resistance-2w\|resistance-4w` | No | `current-dc` | Measurement type. |
| `--nplc VALUE` | No | `1.0` | Integration time in power-line cycles for DC current, DC voltage, DCV ratio, and resistance. Allowed values for DC/resistance/ratio: `0.02`, `0.2`, `1`, `10`, `100`. AC current, AC voltage, Frequency, and Period accept only the neutral default `1.0`. |
| `--auto-zero on\|off\|once` | No | `on` | Auto Zero for supported measurements; see the notes below the table. |
| `--auto-range on\|off` | No | `on` | Enable or disable Auto Range. |
| `--range VALUE` | Required when `--auto-range off` | None | Manual range for the selected measurement. Amps for current, volts for voltage, volts for Frequency/Period input range, and ohms for resistance. |
| `--current-range VALUE` | Current DC only | None | Compatibility alias for `--range` with `current-dc`. Do not combine with `--range`; invalid with AC current, voltage, and resistance measurements. |
| `--ac-bandwidth-hz 3\|20\|200` | AC/Frequency/Period only | Measurement-specific | AC bandwidth/filter setting. AC current/voltage leave it unchanged when omitted; Frequency/Period default to `20` Hz. |
| `--gate-time-s 0.01\|0.1\|1` | Frequency/Period only | `0.1` | Frequency/Period aperture or gate time in seconds. |
| `--freq-period-timeout auto\|1s` | Frequency only | `auto` | Use automatic Frequency timeout or disable auto timeout for the fixed 1-second behavior. Period rejects this option and sends no timeout SCPI. |
| `--current-terminal 3\|10` | Current only | None | Current input terminal for profiles that expose terminal selection; see the notes below the table. |
| `--dcv-input-impedance default\|10m\|auto` | DC Voltage or DCV Ratio only | `default` | DC voltage input impedance. `default` writes no impedance command; `10m` forces 10 MOhm; `auto` enables the instrument Auto mode, which may show HighZ on low DC voltage ranges. |
| `--vm-comp-slope pos\|neg` | No | None | Configure rear-panel VM Comp output pulse slope. Omit to leave VM Comp unchanged. |

Measurement notes:

- `--auto-zero once` is valid only with DC current, DC voltage, and 2-wire
  resistance. DCV ratio accepts only the default/on behavior and writes no
  Auto Zero SCPI; 4-wire resistance, AC measurements, Frequency, and Period
  leave Auto Zero to the instrument.
- The 34461A 10 A range requires `--current-terminal 10`, and
  `--current-terminal 10` is valid only with the 10 A range. The 34460A
  profile rejects current terminal selection.

### Simple trigger and control

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `--trigger-timeout-ms N` | No | `10000` | External/custom trigger wait timeout. Supported range: `500` to `600000`. Timeout re-arms hardware mode and is not itself a capture error. Values that are too short for the expected external edge timing will repeatedly re-arm instead of capturing. |
| `--sw-trigger-port N` | No | `8765` | Local HTTP port for `/command`, `/stop`, and `/status`. Use `0` to let the server choose a port, or use `1024` to `65535`. |
| `--sw-min-interval-ms N` | No | `0` | Minimum interval between accepted software triggers. Use `0` to disable rate limiting, or use `50` to `600000`. |
| `--sw-queue-max N` | No | `0` | Maximum queued software triggers. Supported range: `0` to `10000`; `0` uses the default safety cap. |
| `--trigger-mode software\|external\|immediate\|immediate-custom\|software-custom\|external-custom` | No | `software` | Select exactly one acquisition mode. Supported choices are profile-specific; 34460A base profile excludes `external` and `external-custom`. |
| `--max-samples N` | Simple modes only | None | Stop simple modes automatically after N successful samples. Supported range: `1` to `1000000`. Not valid with custom modes. |
| `--timer-interval-s SECONDS` | No | None | Enable fixed-delay software timer capture. Supported range: `0.5` to `86400` seconds. Valid only with `--trigger-mode software`; also valid when `--trigger-mode` is omitted because software is the default. May be combined with `--max-samples` for bounded timer runs. |
| `--hw-trigger-slope pos\|neg` | No | `neg` | External trigger edge polarity. |
| `--hw-trigger-delay-s SECONDS` | No | `0.0` | Hardware trigger delay, mapped to `TRIG:DEL`. Supported range: `0` to `3600` seconds. |

### Custom and buffer

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `--trigger-count N` | Custom modes only | None | Instrument trigger count. Supported range: `1` to `1000000`. Required for finite custom modes; mutually exclusive with `--trigger-count-infinite`. |
| `--trigger-count-infinite` | Custom modes only | Off | Run until Stop or an error. Requires `--sample-count` and `--allow-buffer-overflow-risk`; enables overflow monitoring. |
| `--monitor-overflow` | Custom modes only | Off | Monitor reading-memory overflow; automatically enabled for Infinity or Stop on overflow. |
| `--stop-on-overflow` | Custom modes only | Off | Stop when overflow is detected. |
| `--sample-count N` | Custom modes only | None | Instrument sample count per trigger. Supported range: `1` to `1000000`. Required with custom modes; not valid with simple modes. |
| `--buffer-drain-size N` | Custom modes only | None | Maximum readings to remove per buffer drain. Supported range: `1` to `10000`, capped by profile reading memory. |
| `--allow-buffer-overflow-risk` | No | Off | Allow custom modes to request more readings than the selected profile reading memory; see the safety note below. |

`--buffer-drain-size` does not change `TRIG:COUNT`, `SAMP:COUNT`, or
instrument reading memory capacity.

> Safety: `--allow-buffer-overflow-risk` depends on draining readings fast
> enough and may lose data or produce SCPI errors. It does not allow
> unsupported ranges, terminals, trigger modes, or `--buffer-drain-size`
> values above reading memory.

### Output and Streaming

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `--csv PATH` | No | Disabled with Streaming; otherwise `data/YYYY-MM-DD-HH-MM-SS.csv` | Explicit CSV output path; empty or whitespace-only paths are rejected with exit code `2`, including dry-run. |
| `--no-csv` | No | Off | Disable CSV output for this run when an external orchestrator persists JSONL `sample` events. Mutually exclusive with `--csv`. |
| `--csv-format full\|data` | No | `data` | `data` writes timestamp, value and unit; `full` preserves the old 10-column CSV with trigger and measurement metadata. |
| `--csv-time-columns elapsed,delta` | No | None | Add one or both relative timing columns in seconds with 3 decimal places. |
| `--status-format text\|jsonl` | No | `text` | Runtime status output format. `jsonl` emits one JSON object per line for agent callers. |
| `--json` | No | Off | Alias for `--status-format jsonl`. |
| `--streaming` | No | Off | Select Run-bound Streaming; requires JSONL. CSV is disabled unless `--csv PATH` is explicit. |

Without Streaming, omitting `--csv` creates a UTC+8 timestamped file under
`data`; parent directories are created only when CSV is enabled. The full
CSV/streaming rules are in [CSV Output](#csv-output).

### Hardware-free execution modes

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `--dry-run` | No | Off | Validate arguments and print the planned measurement, SCPI, read path, and cleanup contract without opening VISA, writing CSV, or starting the HTTP server. |
| `--simulate` | No | Off | Run against a deterministic simulated instrument backend instead of opening a real VISA session. |


Simple simulation may omit `--max-samples`, with or without `--streaming`, to
run without a hidden sample cap, or specify it to finish naturally. For
infinite simulation, the user or Orchestrator must arrange the existing Stop.

`--measurement` defaults to `current-dc`, so existing current logging commands do
not need to specify it. New commands should prefer `--range`; `--current-range`
continues to work for existing DC current scripts. Use `--range` for
`current-ac`, `voltage-dc`, `voltage-dc-ratio`, `voltage-ac`, `frequency`,
`period`, `resistance-2w`, and `resistance-4w`; `--current-range` is rejected
with those measurements.
`--dcv-input-impedance` is valid only with `--measurement voltage-dc` or
`--measurement voltage-dc-ratio`. Use `default` to leave the instrument's
current Input Z setting unchanged, `10m` to force 10 MOhm, or `auto` to enable
the 34461A Auto Input Z behavior. The instrument may display HighZ while Auto
is active on lower DC voltage ranges.

## Agent-Friendly CLI Workflows

Inspect the static tool manifest and capabilities before constructing a
scheduler request, without opening VISA or creating an artifact:

```powershell
.\.venv\Scripts\meters-tool.exe manifest --json
.\.venv\Scripts\meters-tool.exe capabilities --json
.\.venv\Scripts\meters-tool.exe capabilities --model 34461A --json
```

`manifest` reports tool identity and worker protocol compatibility only; see
the `manifest` and `capabilities` entries under
[Command Reference](#command-reference) for the exact payloads.

When `--model` is omitted, the response identifies the Core fallback capability
profile and separately reports that runtime identity detection was not
performed. Product-open live support must be evaluated at the exact
transport/backend scope together with the requested measurement and trigger
mode; the aggregate live validation status alone is not sufficient.

Use `--dry-run` to validate a command and inspect the planned SCPI/read path
without touching the instrument. Dry-run performs no VISA I/O and cannot
auto-detect the model, so a non-simulator resource also needs `--model`:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --model 34461A `
  --trigger-mode immediate `
  --measurement voltage-dc `
  --max-samples 1 `
  --dry-run `
  --status-format jsonl
```

Use `--simulate` for workflow checks without a real VISA session:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "SIM::34461A" `
  --csv ".\data\simulate.csv" `
  --trigger-mode immediate `
  --measurement current-dc `
  --max-samples 2 `
  --simulate `
  --status-format jsonl
```

JSONL output is one JSON object per line. It is intended for agents and scripts;
the default text output remains the human-facing interface. Simulator values are
deterministic workflow data, not real 34461A measurements.

Machine callers should parse JSONL, single-response JSON, and CSV files for
decisions. Human text messages are diagnostic and may change for readability.

See [Meters CLI JSON / JSONL Contract](../../docs/contracts/meters-cli-jsonl-contract.md) for the current schema
and alias rules.

See [Meters Worker Contract](../../docs/contracts/meters-worker-contract.md) for the Meters worker modes, local
control endpoints, status payload, and wrapper artifact/report schema.

When the worker is running, `status` wraps non-mutating `GET /status` and
returns normalized JSON for orchestration health checks:

```powershell
.\.venv\Scripts\meters-tool.exe status --port 8765 --json
```

Recommended orchestrator flow:

1. Run `start-trigger-record --dry-run --status-format jsonl` and validate the
   plan object.
2. Run the same command with `--simulate --status-format jsonl` and a finite
   bound such as `--max-samples`.
3. For live acquisition, start the worker with an explicit `--resource`; do not
   scan, infer, or guess the VISA resource in an unattended live run.
4. Wait for the JSONL `ready` event or run `wait-ready --port 8765 --json`,
   then call `status --port 8765 --json` to verify the `run_id`.
5. Use `POST /command` only for software-triggered modes, and `POST /stop` for
   graceful stop.
6. Read stdout JSONL and the default CSV output for run results. With
   `--no-csv --status-format jsonl` (or `--json`), persist the JSONL `sample`
   events instead; `--no-csv` alone does not enable JSONL.

See [Meters Orchestrator Workflows](../../docs/contracts/meters-orchestrator-workflows.md) for a complete
Python subprocess workflow.

The `ready` event and `wait-ready` mean the local control plane can accept
`/command`, `/stop`, and `/status` requests. They are not first-sample signals.
Use the JSONL `run_id` as the correlation key between stdout runtime events and
`status` or direct `GET /status` responses from the same run.

### send-command --format json

```powershell
.\.venv\Scripts\meters-tool.exe send-command --port 8765 --format json
```

Output:

```json
{"command": "software_trigger", "event": "send-command", "http_status": 202,
 "job_id": null, "message": "command accepted", "schema_version": 2,
 "status": "accepted", "timestamp_utc": "2026-05-18T..."}
```

Local validation and worker HTTP `400` responses exit with code 2. HTTP `409`,
`429`, connection/request failures, and invalid or empty successful response
bodies exit with code 3. Structured JSON diagnostics merge worker `command`,
`job_id`, `reason`, `error`, and `message` fields when available.

### stop --format json

```powershell
.\.venv\Scripts\meters-tool.exe stop --port 8765 --format json
```

Output:

```json
{"event": "stop", "http_status": 202, "message": "stop accepted",
 "schema_version": 2, "status": "accepted", "timestamp_utc": "2026-05-18T..."}
```

On Windows, if the endpoint is not listening (process already stopped),
exits with code 0 and emits `{"status": "already_stopped", ...}`. This
already-stopped success is a Windows behavior; on other platforms a refused
connection is reported as a connection failure with exit code 3.

### status --format json

```powershell
.\.venv\Scripts\meters-tool.exe status --port 8765 --format json
```

Output includes `event: "status"`, `reachable`, `ok`, `running`,
`stopping`, `run_id`, worker URLs, queue fields, `captured`, `errors`, and
`fatal_error`. `ok` is worker health: it is `true` only when the endpoint is
reachable and `fatal_error` is `null`.

### wait-ready --format json

```powershell
.\.venv\Scripts\meters-tool.exe wait-ready --port 8765 --timeout-ms 10000 --format json
```

`wait-ready` requires a valid Worker schema `3` response from `/status` with
HTTP `200`, `worker_state: "running"`, and `fatal_error: null`. It adds
`attempts`, `elapsed_ms`, and `timeout_ms` to the schema `2` normalized status
object. If readiness is not reached before the deadline, including invalid or
incompatible status responses, it exits with code 3.

### read-errors --format json

`read-errors --json` (or `--format json`) emits one standalone CLI schema `2`
object, not a Worker schema `3` response. It includes `command: "read-errors"`.
A completed query has `event: "read-errors"` and `status: "ok"`, with `mode`,
`model`, `max_reads`, `reads`, `termination`, `queue_cleared`, and ordered
`errors` entries containing integer `code` and string `message`. `reads`
includes the terminating zero-code reply when present; that reply is not
included in `errors`.

| Outcome | `termination` | `queue_cleared` | Exit code |
| --- | --- | --- | --- |
| Zero-code reply | `no_error` | `true` | `0` |
| Nonzero reply at read limit | `max_reads` | `false` | `0` |
| Dry-run (zero reads, empty `errors`) | `dry_run` | `false` | `0` |
| Validation/usage error | — | — | `2` |
| Instrument communication failure or invalid reply | `failed` (in `partial_result`, if present) | `false` (in `partial_result`, if present) | `3` |

- Exit code `0` and `status: "ok"` indicate a completed query, not an absence
  of SCPI errors. Check `errors` for instrument errors and `queue_cleared` to
  confirm the queue was drained.
- Dry-run uses `event: "dry_run"` and `status: "dry_run"`.
- A rejected request or instrument failure emits `event: "error"`,
  `status: "error"`, `message`, and `exit_code`. If errors were already
  retrieved, `partial_result` preserves them and counts parsed replies before
  failure.
- Do not assume a failed query left the queue unchanged.
See the [CLI JSON / JSONL Contract](../contracts/meters-cli-jsonl-contract.md#scpi-error-queue)
for the response contract.

### Exit Codes

| Code | Meaning |
| --- | --- |
| `0` | Success, including reachable `status` with `fatal_error` and, on Windows, `stop` when the endpoint is already stopped. |
| `1` | `user-guide` could not open the bundled guide: the guide file is missing, or opening it in the browser failed. |
| `2` | Validation or usage error before the requested operation runs. |
| `3` | Runtime, connection, HTTP request failure, invalid `/status` JSON, or `wait-ready` timeout. |


## Main Numeric Ranges

The CLI validates user input before opening the instrument, and values outside
the accepted ranges fail fast with a clear error. This table lists the main
numeric ranges only; it is not a complete list of every validated argument.
For the complete limits, see the option tables above and
`meters-tool <command> --help`.

| Argument | Accepted values |
| --- | --- |
| `--measurement` | `current-dc`, `voltage-dc`, `voltage-dc-ratio`, `current-ac`, `voltage-ac`, `frequency`, `period`, `resistance-2w`, `resistance-4w` |
| `--auto-zero` | `on`, `off`, or `once`, with measurement-specific limits |
| `--auto-range` | `on` or `off` |
| `--ac-bandwidth-hz` | `3`, `20`, or `200`, AC current/voltage and Frequency/Period only |
| `--gate-time-s` | `0.01`, `0.1`, or `1`, Frequency/Period only |
| `--freq-period-timeout` | `auto` or `1s`, Frequency only |
| `--current-terminal` | `3` or `10`, current measurements only |
| `--status-format` | `text` or `jsonl` |
| `--timeout-ms` | `100` to `600000` |
| `--trigger-timeout-ms` | `500` to `600000` |
| `--sw-trigger-port` | `0`, or `1024` to `65535`; `0` lets the server choose |
| `--sw-min-interval-ms` | `0`, or `50` to `600000`; `0` disables throttling |
| `--sw-queue-max` | `0` to `10000`; `0` uses the default safety cap |
| `read-errors --max-reads` | Positive integer (`>= 1`); default `20` |
| `--max-samples` | `1` to `1000000`, simple modes only |
| `--trigger-count`, `--sample-count` | `1` to `1000000`, custom modes only |
| `--timer-interval-s` | `0.5` to `86400` seconds, software mode only |
| `--buffer-drain-size` | `1` to `10000`, custom modes only and capped by reading memory |
| `--hw-trigger-delay-s` | `0` to `3600` seconds |
| `send-command --port`, `stop --port`, `status --port`, `wait-ready --port` | `1` to `65535` |
| `send-command --timeout-ms`, `stop --timeout-ms`, `status --timeout-ms`, `wait-ready --timeout-ms` | `100` to `600000` |
| `send-command --format`, `stop --format`, `status --format`, `wait-ready --format` | `text` or `json` |

For Agent or automation use, `start-trigger-record --status-format jsonl` and
the `--json` alias emit one `ready` event after the local HTTP control plane
starts. The event includes `command_url`, `stop_url`, and `status_url`. Treat it
as the signal that `/command`, `/stop`, and non-mutating `/status` requests can
be sent; it is not a first-sample or measurement-complete signal.

Trigger timeout behavior:

- `--trigger-timeout-ms` is most important for external trigger modes. If it
  is shorter than the expected time between external edges, the console keeps
  printing hardware trigger timeout/re-arm status, and no capture may occur
  until a future edge arrives inside the timeout window.
- In software mode, this value is used only as part of the worker polling
  cadence and is capped internally at 200 ms per wait; it is not a
  measurement-completion timeout.
- For Agent or automation use, classify trigger wait outcomes conservatively:
  an external trigger edge that has not arrived yet is a normal waiting
  condition, not an error.
- In simple external mode, repeated PyVISA status-byte poll timeouts are
  diagnosed without becoming fatal acquisition failures:
  - the 5th consecutive timeout emits a warning;
  - the 25th consecutive timeout increments `errors` and emits a degraded
    status;
  - every additional 25 consecutive timeouts increments `errors` again;
  - a successful status-byte poll resets the consecutive timeout count.
- Actual `READ?`, `FETC?`, connection, identity, or SCPI command failures are
  acquisition errors and may be fatal.

Manual range values are whitelisted per measurement type:

| Measurement | Allowed `--range` values |
| --- | --- |
| `current-dc` | 34461A: `0.0001`, `0.001`, `0.01`, `0.1`, `1`, `3`, `10` A; 34460A: up to `3` A |
| `current-ac` | 34461A: `0.0001`, `0.001`, `0.01`, `0.1`, `1`, `3`, `10` A; 34460A: up to `3` A |
| `voltage-dc` | `0.1`, `1`, `10`, `100`, `1000` V |
| `voltage-dc-ratio` | `0.1`, `1`, `10`, `100`, `1000` V |
| `voltage-ac` | `0.1`, `1`, `10`, `100`, `750` V |
| `frequency` | `0.1`, `1`, `10`, `100`, `750` V input range |
| `period` | `0.1`, `1`, `10`, `100`, `750` V input range |
| `resistance-2w` | `100`, `1000`, `10000`, `100000`, `1000000`, `10000000`, `100000000` Ohm |
| `resistance-4w` | `100`, `1000`, `10000`, `100000`, `1000000`, `10000000`, `100000000` Ohm |

Additional validation rules:

- `--auto-range off` requires a manual range. For `current-dc`, either
  `--range` or the compatibility alias `--current-range` is accepted. For all
  other measurements, use `--range`.
- `--range` and `--current-range` cannot be used together.
- `--current-range` is valid only with `--measurement current-dc`.
- `--dcv-input-impedance` values other than `default` are valid only with
  `--measurement voltage-dc` or `--measurement voltage-dc-ratio`.
- DC, DCV ratio, and resistance measurements accept only these NPLC values:
  `0.02`, `0.2`, `1`, `10`, `100`.
- AC current, AC voltage, Frequency, and Period reject non-default NPLC values.
  Omit `--nplc` or pass `--nplc 1.0`.
- `--auto-zero once` is valid only with `current-dc`, `voltage-dc`, and
  `resistance-2w`.
- `voltage-dc-ratio` accepts only default/on Auto Zero behavior.
- `--ac-bandwidth-hz` is valid only with `current-ac`, `voltage-ac`,
  `frequency`, or `period`.
- `--gate-time-s` is valid only with `frequency` or `period`.
- `--freq-period-timeout` is valid only with `frequency`.
- `--current-terminal` is valid only with current measurements on profiles that
  expose terminal selection. The 34461A 10 A range requires
  `--current-terminal 10`, and `--current-terminal 10` requires the 10 A range.
  The 34460A profile rejects current terminal selection.
- 34460A base profile rejects `external` and `external-custom` trigger modes.
- Custom modes require `--sample-count` and either `--trigger-count` or
  `--trigger-count-infinite`; simple modes reject these options. Infinity also
  requires `--allow-buffer-overflow-risk` and enables overflow monitoring.
- Custom modes reject `--max-samples`; simple modes use `--max-samples` for
  bounded runs.
- `--buffer-drain-size` and `--allow-buffer-overflow-risk` are valid only with
  custom modes.
- Custom modes reject `trigger_count * sample_count` above the selected profile
  reading memory unless `--allow-buffer-overflow-risk` is set. The limit is
  10000 for 34461A and 1000 for 34460A.
- `--timer-interval-s` requires software mode. It is valid with the default
  trigger mode because omitted `--trigger-mode` resolves to `software`. It may
  be combined with `--max-samples` to stop after a fixed number of timer rows.

## Examples

These examples are ordered as a practical usage path: first identify a live
resource, then run one-sample smoke checks, then use the trigger mode that fits
the experiment. The resource strings shown below are illustrative placeholders.
Use exact values returned by VISA discovery and CSV paths appropriate for your
instrument and test run.

Dry-run examples include `--model 34461A` because dry-run performs no VISA I/O
and cannot auto-detect the model from a non-simulator resource; substitute
`--model 34460A` when planning for a 34460A. Expected-row notes below name the
default `data` CSV fields first; `measurement_type`, `trigger_source`, and
metadata fields appear only with `--csv-format full` (see
[CSV Output](#csv-output)).

Smoke-test overview (the full copyable commands remain in each section):

| Measurement | Section | Measurement-specific flags | Expected `unit` |
| --- | --- | --- | --- |
| `current-dc` | [Current DC](#current-dc-smoke-test) | `--range`, `--current-terminal` for 10 A | `A` |
| `voltage-dc` | [Voltage DC](#voltage-dc-smoke-tests) | `--dcv-input-impedance` | `V` |
| `voltage-dc-ratio` | [DCV Ratio](#dcv-ratio-smoke-tests) | signal/reference wiring | `ratio` |
| `current-ac` / `voltage-ac` | [AC Current And Voltage](#ac-current-and-voltage-smoke-tests) | `--ac-bandwidth-hz` | `A` / `V` |
| `frequency` / `period` | [Frequency And Period](#frequency-and-period-smoke-tests) | `--ac-bandwidth-hz`, `--gate-time-s`, `--freq-period-timeout` (frequency) | `Hz` / `s` |
| `resistance-2w` | [Resistance 2-Wire](#resistance-2-wire-smoke-tests) | Kelvin not required | `Ohm` |
| `resistance-4w` | [Resistance 4-Wire](#resistance-4-wire-smoke-tests) | Kelvin HI/LO Sense wiring | `Ohm` |

Before running the live examples below, copy an exact resource returned by
`list-resources --live-only` and set it once for the current PowerShell session:

```powershell
$env:METER_RESOURCE = "USB0::...::INSTR"
```

`METER_RESOURCE` is a PowerShell documentation example only. The CLI does not
read or search this environment variable; pass the selected resource explicitly
with `--resource "$env:METER_RESOURCE"`. The dry-run examples use the same
explicit variable for consistency. Do not guess, scan and auto-select, or
hard-code a real instrument resource.

### List VISA Resources

```powershell
.\.venv\Scripts\meters-tool.exe list-resources
```

Verify which resources are live:

```powershell
.\.venv\Scripts\meters-tool.exe list-resources --verify
```

Verification only opens each resource, queries `*IDN?`, and closes the session
and resource manager. It does not execute acquisition cleanup or
release-to-local SCPI. ASRL/RS-232 verification uses a short bounded timeout
and reports stale serial timeouts concisely.

Show only live resources and hide stale VISA cache entries:

```powershell
.\.venv\Scripts\meters-tool.exe list-resources --live-only
```

Use JSON output for scripts:

```powershell
.\.venv\Scripts\meters-tool.exe list-resources --verify --format json
```

For ASRL/RS-232 discovery only, optional termination settings can help a serial
device answer `*IDN?` during verification:

```powershell
.\.venv\Scripts\meters-tool.exe list-resources --verify `
  --serial-read-termination CRLF `
  --serial-write-termination LF
```

These serial termination options apply only while verifying ASRL resources in
`list-resources`. They are not acquisition runtime settings and are not applied
to USB or TCPIP resources.

Preview the discovery contract without touching VISA:

```powershell
.\.venv\Scripts\meters-tool.exe list-resources --dry-run --live-only --json
```

Verified output is tab-separated:

```text
live    USB0::...::INSTR    Keysight Technologies,34461A,...
stale   USB0::OLD::RESOURCE::INSTR                     VisaIOError: ...
stale   ASRL6::INSTR                                   ASRL verification timed out after 1000 ms
```

`--live-only` still verifies each resource, but suppresses stale rows. If no
resource answers, text output prints:

```text
no live VISA resources found
```

Abbreviated schema 2 JSON example (timestamp and resource details are
illustrative):

```json
{
  "count": 1,
  "diagnostic_hints": [],
  "event": "list-resources",
  "live_count": 1,
  "resources": [
    {
      "detail": "Keysight Technologies,34461A,...",
      "live": true,
      "resource": "USB0::...::INSTR",
      "status": "live"
    }
  ],
  "schema_version": 2,
  "stale_count": 0,
  "timestamp_utc": "2026-05-18T...",
  "visa_library": null,
  "verify": true
}
```

`--live-only --format json` keeps the same resource record shape, filters out
stale entries, and adds `live_only`:

```json
{
  "count": 1,
  "diagnostic_hints": [],
  "event": "list-resources",
  "live_count": 1,
  "live_only": true,
  "resources": [
    {
      "detail": "Keysight Technologies,34461A,...",
      "live": true,
      "resource": "USB0::...::INSTR",
      "status": "live"
    }
  ],
  "schema_version": 2,
  "stale_count": 0,
  "timestamp_utc": "2026-05-18T...",
  "visa_library": null,
  "verify": true
}
```

Example resource strings:

```text
USB0::...::INSTR
TCPIP0::...::hislip0::INSTR
```

Copy actual values directly from VISA discovery output; do not construct
resource strings manually.

### Read the SCPI Error Queue

After stopping acquisition and ensuring exclusive control, use the explicit
VISA resource supplied by the operator. These reads consume queued errors;
capture the output before repeating the command. Choose text or JSON output
(the two commands are alternatives).

```powershell
.\.venv\Scripts\meters-tool.exe read-errors --resource "<VISA_RESOURCE>" --max-reads 20
.\.venv\Scripts\meters-tool.exe read-errors --resource "<VISA_RESOURCE>" --max-reads 20 --json
```

For a supported 34461A TCPIP connection using PyVISA-py:

```powershell
.\.venv\Scripts\meters-tool.exe read-errors --resource "<VISA_RESOURCE>" --visa-library "@py" --json
```

For offline development without a physical instrument:

```powershell
.\.venv\Scripts\meters-tool.exe read-errors --simulate --model 34461A
.\.venv\Scripts\meters-tool.exe read-errors --dry-run --model 34461A
```

### Real-Instrument Acquisition Path

Use this order when preparing a live acquisition:

1. Run `list-resources --live-only` and choose a live resource. Use
   `list-resources --verify` instead when you need to diagnose stale VISA cache
   entries.
2. Run a one-sample current, voltage, frequency, period, or resistance smoke test with
   `--trigger-mode immediate` and `--max-samples 1`.
3. Run the specific trigger mode needed for the experiment: software (optionally
   timed), external, immediate, or custom/buffered.
4. Confirm the CSV `unit` and row count; with `--csv-format full`, also
   confirm `measurement_type` and `trigger_source`.
5. Confirm graceful stop behavior with `stop`, Ctrl+C, Ctrl+Break, or `q`
   before relying on long unattended runs.

Before relying on unattended acquisition, start with an operator-provided VISA
resource for a connected supported model and a Product-open exact
transport/backend scope. Use immediate mode, Auto Range on, and
`--max-samples 1`, then expand to the intended measurement, trigger mode, and
buffered mode. Compare the CLI CSV row with the connected model's front-panel
reading where applicable. Keep model-specific restrictions, including 34460A's
USB/system-VISA scope, 1000-reading limit, and lack of base-profile external
trigger support.

### Current DC Smoke Test

One immediate current sample:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\current_smoke.csv" `
  --trigger-mode immediate `
  --measurement current-dc `
  --auto-range off `
  --range 0.1 `
  --auto-zero off `
  --nplc 1.0 `
  --max-samples 1
```

For current rows, expect `unit=A` in the default CSV; with
`--csv-format full`, also expect `measurement_type=current_dc`.

Dry-run 10 A terminal check:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --model 34461A `
  --trigger-mode immediate `
  --measurement current-dc `
  --auto-range off `
  --range 10 `
  --current-terminal 10 `
  --max-samples 1 `
  --dry-run `
  --status-format jsonl
```

Simulated 10 A terminal workflow check:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "SIM::34461A" `
  --csv ".\data\simulate_current_10a_terminal.csv" `
  --trigger-mode immediate `
  --measurement current-dc `
  --auto-range off `
  --range 10 `
  --current-terminal 10 `
  --max-samples 1 `
  --simulate `
  --status-format jsonl
```

Live 10 A terminal smoke check. Run this only after the operator has confirmed
the current path is safe for the 10 A input terminal and expected current.

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\current_10a_terminal_smoke.csv" `
  --trigger-mode immediate `
  --measurement current-dc `
  --auto-range off `
  --range 10 `
  --current-terminal 10 `
  --auto-zero once `
  --nplc 1.0 `
  --max-samples 1 `
  --status-format jsonl
```

### Software Trigger, Bounded Run

Terminal 1, start recording and wait for five software triggers:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\software_5.csv" `
  --trigger-mode software `
  --max-samples 5 `
  --measurement current-dc `
  --auto-range off `
  --range 0.1 `
  --auto-zero on `
  --nplc 1.0
```

Terminal 2, send one software trigger:

```powershell
.\.venv\Scripts\meters-tool.exe send-command --port 8765
```

Run the `send-command` command five times. The worker stops automatically after
five successful samples because of `--max-samples 5`.

### Voltage DC Smoke Tests

Dry-run Auto Zero once check:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --model 34461A `
  --trigger-mode immediate `
  --measurement voltage-dc `
  --auto-zero once `
  --max-samples 1 `
  --dry-run `
  --status-format jsonl
```

Simulated Auto Zero once workflow check:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "SIM::34461A" `
  --csv ".\data\simulate_voltage_auto_zero_once.csv" `
  --trigger-mode immediate `
  --measurement voltage-dc `
  --auto-zero once `
  --max-samples 1 `
  --simulate `
  --status-format jsonl
```

Auto range, one immediate voltage sample:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\voltage_auto_smoke.csv" `
  --trigger-mode immediate `
  --measurement voltage-dc `
  --auto-range on `
  --auto-zero off `
  --nplc 1.0 `
  --max-samples 1
```

Manual 10 V range, one immediate voltage sample:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\voltage_range10_smoke.csv" `
  --trigger-mode immediate `
  --measurement voltage-dc `
  --auto-range off `
  --range 10 `
  --auto-zero off `
  --nplc 1.0 `
  --max-samples 1
```

Live Auto Zero once smoke check:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\voltage_auto_zero_once_smoke.csv" `
  --trigger-mode immediate `
  --measurement voltage-dc `
  --auto-range on `
  --auto-zero once `
  --nplc 1.0 `
  --max-samples 1 `
  --status-format jsonl
```

For voltage rows, expect `unit=V` in the default CSV; with
`--csv-format full`, also expect `measurement_type=voltage_dc`.
Voltage can also be selected with custom/buffered modes through
`--measurement voltage-dc`; those paths use the same measurement configuration
and the existing custom-mode trigger/read flow. Run a longer buffered
acquisition check with the operator-provided VISA resource before relying on
voltage buffered acquisition for production runs.

DCV Input Z smoke check, Auto mode:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\voltage_dcv_input_z_auto_smoke.csv" `
  --trigger-mode immediate `
  --measurement voltage-dc `
  --auto-range on `
  --dcv-input-impedance auto `
  --auto-zero off `
  --nplc 1.0 `
  --max-samples 1
```

DCV Input Z smoke check, fixed 10 MOhm:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\voltage_dcv_input_z_10m_smoke.csv" `
  --trigger-mode immediate `
  --measurement voltage-dc `
  --auto-range on `
  --dcv-input-impedance 10m `
  --auto-zero off `
  --nplc 1.0 `
  --max-samples 1
```

For these checks, confirm the front panel Input Z state changes as expected:
`auto` should select Auto and may show HighZ on lower DC voltage ranges, while
`10m` should select fixed 10 MOhm.

### DCV Ratio Smoke Tests

DCV Ratio uses the existing `VOLT:DC:RAT` implementation. It is Product-open
for supported 34461A scopes and for 34460A only on USB/system-VISA.
Connect the signal and reference leads according to the instrument manual
before running live; a miswired ratio measurement can look numerically
plausible while measuring the wrong relationship.

Dry-run DCV Ratio check:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --model 34461A `
  --trigger-mode immediate `
  --measurement voltage-dc-ratio `
  --max-samples 1 `
  --dry-run `
  --status-format jsonl
```

Simulated DCV Ratio workflow check:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "SIM::34461A" `
  --csv ".\data\simulate_voltage_dc_ratio.csv" `
  --trigger-mode immediate `
  --measurement voltage-dc-ratio `
  --max-samples 1 `
  --simulate `
  --status-format jsonl
```

Product-open 34461A supported scope or 34460A USB/system-VISA live DCV Ratio
smoke check:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\voltage_dc_ratio_smoke.csv" `
  --trigger-mode immediate `
  --measurement voltage-dc-ratio `
  --auto-range on `
  --nplc 1.0 `
  --max-samples 1 `
  --status-format jsonl
```

For DCV Ratio rows, expect `unit=ratio` in the default CSV. With
`--csv-format full`, also expect `measurement_type=voltage_dc_ratio` and
`measurement_metadata` containing signal/reference voltage fields when the
backend supports `DATA2?`; the same metadata is present in JSONL `sample`
events.

### AC Current And Voltage Smoke Tests

AC current and AC voltage use the same trigger/read flow as other scalar
measurements. They configure the connected supported model's AC function,
Auto Range/manual range, and optional AC bandwidth. The CLI does not write
NPLC or Auto Zero SCPI for AC measurements. For live smoke testing, start with
immediate mode, Auto Range on, and `--max-samples 1`, then compare the CLI CSV
row to the connected model's front-panel reading.

Dry-run AC bandwidth check:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --model 34461A `
  --trigger-mode immediate `
  --measurement voltage-ac `
  --ac-bandwidth-hz 20 `
  --max-samples 1 `
  --dry-run `
  --status-format jsonl
```

Simulated AC bandwidth workflow check:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "SIM::34461A" `
  --csv ".\data\simulate_voltage_ac_bw20.csv" `
  --trigger-mode immediate `
  --measurement voltage-ac `
  --ac-bandwidth-hz 20 `
  --max-samples 1 `
  --simulate `
  --status-format jsonl
```

Suggested Auto Range AC voltage smoke test:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\voltage_ac_auto_smoke.csv" `
  --trigger-mode immediate `
  --measurement voltage-ac `
  --ac-bandwidth-hz 20 `
  --auto-range on `
  --max-samples 1
```

Suggested manual-range AC current smoke test:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\current_ac_range100ma_smoke.csv" `
  --trigger-mode immediate `
  --measurement current-ac `
  --auto-range off `
  --range 0.1 `
  --max-samples 1
```

For AC rows, expect `unit=V` (voltage) or `unit=A` (current) in the default
CSV; with `--csv-format full`, also expect `measurement_type=voltage_ac` or
`measurement_type=current_ac`. During live smoke testing, compare the CLI CSV
row to the connected model's front-panel reading before relying on longer
acquisitions.

### Frequency And Period Smoke Tests

Frequency and Period share the scalar `READ?`, hardware-triggered `FETC?`, and
buffered capture paths. Their effective defaults are Auto Range, `20` Hz AC
filter, and `0.1` s gate time. Frequency defaults to automatic timeout. Period
sends no timeout SCPI and leaves the instrument's existing Period timeout state
unchanged.

Preview each setup before live I/O:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --model 34461A `
  --measurement frequency `
  --trigger-mode immediate `
  --max-samples 1 `
  --dry-run `
  --status-format jsonl

.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --model 34461A `
  --measurement period `
  --trigger-mode immediate `
  --max-samples 1 `
  --dry-run `
  --status-format jsonl
```

After reviewing the plans, a bounded Auto Range live smoke run uses the same
commands without `--dry-run` and with an explicit `--csv` path. Run Frequency
and Period separately, one sample each, and compare the CSV value to the front
panel. Frequency rows use `unit=Hz` and Period rows use `unit=s` in the
default CSV; with `--csv-format full`, they also carry
`measurement_type=frequency` and `measurement_type=period`.

### Resistance 2-Wire Smoke Tests

Auto range, one immediate resistance sample:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\resistance_2w_auto_smoke.csv" `
  --trigger-mode immediate `
  --measurement resistance-2w `
  --auto-range on `
  --auto-zero off `
  --nplc 1.0 `
  --max-samples 1
```

Manual 1000 Ohm range, one immediate resistance sample:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\resistance_2w_range1000_smoke.csv" `
  --trigger-mode immediate `
  --measurement resistance-2w `
  --auto-range off `
  --range 1000 `
  --auto-zero off `
  --nplc 1.0 `
  --max-samples 1
```

For resistance rows, expect `unit=Ohm` in the default CSV; with
`--csv-format full`, also expect `measurement_type=resistance_2w`. The measured value should be plausible for the connected resistor or
open/fixture condition. `resistance-2w` can also be selected with the existing
software (optionally timed), external, and custom/buffered modes; run a focused
real-instrument check before relying on those resistance trigger paths in
production.

### Resistance 4-Wire Smoke Tests

These commands use the same trigger/read flow as other scalar measurements, but
the 4-wire SCPI function is `FRES`. The CLI does not write `FRES:ZERO:AUTO`
because the 34461A handles 4-wire resistance Auto Zero internally.

Auto range, one immediate 4-wire resistance sample:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\resistance_4w_auto_smoke.csv" `
  --trigger-mode immediate `
  --measurement resistance-4w `
  --auto-range on `
  --nplc 1.0 `
  --max-samples 1
```

Manual 1000 Ohm range, one immediate 4-wire resistance sample:

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\resistance_4w_range1000_smoke.csv" `
  --trigger-mode immediate `
  --measurement resistance-4w `
  --auto-range off `
  --range 1000 `
  --nplc 1.0 `
  --max-samples 1
```

For 4-wire resistance rows, expect `unit=Ohm` in the default CSV; with
`--csv-format full`, also expect `measurement_type=resistance_4w`. Use Kelvin leads or the appropriate HI/LO Sense wiring
for the selected front or rear terminals.

### Software Trigger With Metadata

```powershell
.\.venv\Scripts\meters-tool.exe send-command `
  --port 8765 `
  --arguments-json "{""metadata"":{""batch"":""A1"",""operator"":""lab""}}"
```

The metadata is accepted by the command endpoint and appears in JSONL samples.
Use `--csv-format full` to also write it to the CSV `trigger_metadata` field
as a JSON object string.

### Software Trigger Rate Limit And Queue Limit

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\software_limited.csv" `
  --trigger-mode software `
  --sw-min-interval-ms 250 `
  --sw-queue-max 10 `
  --max-samples 10
```

If triggers arrive faster than `--sw-min-interval-ms` or the software queue is
full, the HTTP endpoint returns `429`.

### Software Timer, Bounded Run

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\software_timer_100.csv" `
  --trigger-mode software `
  --timer-interval-s 1.0 `
  --max-samples 100 `
  --auto-range off `
  --range 0.1 `
  --auto-zero off `
  --nplc 1.0
```

This mode is PC-controlled and uses `READ?`. It is intended as a convenience
recording mode, not a no-loss precision timing mode.

### External Hardware Trigger, Bounded Run

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\external_10.csv" `
  --trigger-mode external `
  --max-samples 10 `
  --hw-trigger-slope neg `
  --trigger-timeout-ms 10000 `
  --auto-range off `
  --range 0.1 `
  --auto-zero on `
  --nplc 1.0
```

Each accepted external trigger edge should produce one CSV row; with
`--csv-format full`, that row carries `trigger_source=hardware`. Hardware trigger timeout is treated as a normal
protective re-arm condition; it should not be counted as an error by itself.

### Immediate Mode, Bounded Run

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\immediate_100.csv" `
  --trigger-mode immediate `
  --max-samples 100 `
  --auto-range off `
  --range 0.1 `
  --auto-zero off `
  --nplc 1.0
```

Immediate mode does not wait for `send-command` or external trigger edges. Use
`--max-samples` to avoid an accidental long continuous run.

### Immediate Custom Mode

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\immediate_custom_1000.csv" `
  --trigger-mode immediate-custom `
  --trigger-count 1 `
  --sample-count 1000 `
  --auto-range off `
  --range 0.1 `
  --auto-zero off `
  --nplc 1.0
```

This mode uses the selected profile's reading memory to reduce per-sample
`READ?` communication overhead. It is not an instrument internal timer mode:
sample cadence is still
set by measurement speed, DC/resistance NPLC and Auto Zero, Auto Range, range
settling, and instrument trigger/sample behavior. With `--csv-format full`,
CSV `trigger_metadata` marks custom rows with
`time_basis=pc_data_remove_time_not_instrument_sample_time`.
The expected row count is `trigger_count * sample_count`. Requests above the
selected profile reading memory are rejected unless `--allow-buffer-overflow-risk`
is set.

### Software Custom Mode

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\software_custom_20.csv" `
  --trigger-mode software-custom `
  --trigger-count 2 `
  --sample-count 10 `
  --auto-range off `
  --range 0.1 `
  --auto-zero off `
  --nplc 1.0
```

From another PowerShell window, send one bus trigger per requested trigger:

```powershell
.\.venv\Scripts\meters-tool.exe send-command
.\.venv\Scripts\meters-tool.exe send-command
```

This mode arms the DMM with `TRIG:SOUR BUS`, `TRIG:COUNT`, and `SAMP:COUNT`.
Each accepted HTTP `send-command` sends one `*TRG`. The expected row count is
still `trigger_count * sample_count`; `trigger_count=2` and `sample_count=10`
should produce 20 CSV rows.

### External Custom Mode

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\external_custom_10.csv" `
  --trigger-mode external-custom `
  --trigger-count 1 `
  --sample-count 10 `
  --hw-trigger-slope neg `
  --hw-trigger-delay-s 0 `
  --auto-range off `
  --range 0.1 `
  --auto-zero off `
  --nplc 1.0
```

This mode arms the DMM with `TRIG:SOUR EXT`, `TRIG:SLOP`, `TRIG:COUNT`,
`SAMP:COUNT`, and `TRIG:DEL`, then drains completed readings from memory with
`DATA:POINts?` / `DATA:REMove?`. Each external trigger edge advances the DMM
trigger sequence. The expected row count is `trigger_count * sample_count`;
`trigger_count=1` and `sample_count=10` should produce 10 CSV rows after one
external edge.

### LAN Resource Example

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\lan_software.csv" `
  --trigger-mode software `
  --max-samples 5
```

If `list-resources` still shows an old USB resource after unplugging, show only
resources that still answer with:

```powershell
.\.venv\Scripts\meters-tool.exe list-resources --live-only
```

Use `list-resources --verify` when you want to see both live and stale entries
for diagnosis.

### Slower High-Accuracy DC/Resistance Setup

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\software_high_accuracy.csv" `
  --trigger-mode software `
  --auto-range off `
  --range 0.1 `
  --auto-zero on `
  --nplc 10.0
```

`--nplc 10.0` with `--auto-zero on` is slow for DC/resistance measurements. For
faster external trigger pacing, consider lower NPLC and Auto Zero off, for
example `--nplc 1.0 --auto-zero off`. AC, Frequency, and Period measurements
do not use Auto Zero and accept only neutral `--nplc 1.0`.

### VM Comp Slope

Omit `--vm-comp-slope` unless you need to configure the rear-panel VM Comp output
pulse slope.

```powershell
.\.venv\Scripts\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --csv ".\data\vm_comp_pos.csv" `
  --trigger-mode software `
  --max-samples 5 `
  --vm-comp-slope pos
```

## Stopping A Run

The worker prints the local control endpoints when it starts:

```text
command endpoint: http://127.0.0.1:8765/command
software stop endpoint: http://127.0.0.1:8765/stop
software status endpoint: http://127.0.0.1:8765/status
local stop keys: Ctrl+C, Ctrl+Break, q
```

Stop from another terminal:

```powershell
.\.venv\Scripts\meters-tool.exe stop --port 8765
```

Other supported stop methods:

- Press Ctrl+C in the recording terminal.
- Press Ctrl+Break in the recording terminal.
- Press `q` in the recording terminal.
- Use `--max-samples N` so the worker stops after N successful captures.

Expected cleanup output includes:

```text
stop request received
recording stopped
release_to_local: ...
cleanup_release_to_local: ...
software trigger server stopped
```

On Windows, if `stop` is sent after the worker already exited, it may print
`already stopped (endpoint not listening)`, which is treated as success; see
[stop --format json](#stop---format-json) for the platform limit of this
already-stopped behavior.

## Console Status Output

During software-triggered runs, `waiting trigger` is printed once for each
continuous wait period instead of repeating on every short poll timeout.
`software-custom` mode follows the same policy for
`waiting software custom trigger`.

For Agent automation, human-readable status lines can help diagnose waiting and
polling behavior, but stable pass/fail decisions should still rely on process
exit code, CSV row count, `captured=X errors=Y`, and explicit fatal error text.

Successful captures print the count and latest display value, for example:

```text
[status] captured=1 value=12.3 mA
[status] captured=2 value=1.23 kOhm
```

Display prefixes such as `mA`, `mV`, `kOhm`, and `MOhm` are console-only. CSV
rows continue to store the raw value in the measurement base unit (`A`, `V`,
`ratio`, `Hz`, `s`, or `Ohm`). Custom/buffered modes may drain multiple
readings at once; the console status shows the last sample in that drain batch.

## CSV Output

The default `data` layout contains `timestamp_utc_plus_8,value,unit`.
Use `--csv-format full` for the prior 10-column CSV including metadata.
Use `--csv-time-columns elapsed,delta` to append `elapsed_s,delta_t_s`.
Both time columns are optional and can be requested individually. The first
elapsed value is `0.000`; the first interval is blank. Time differences use
PC writer-arrival time, not an instrument ADC clock; multiple buffered readings
returned together share one time and subsequent rows in that batch report
`delta_t_s=0.000`.

Without `--streaming`, if `--csv` is omitted, the worker writes to a UTC+8 timestamped file under
`data`, for example `data/2026-05-11-14-30-05.csv`. Passing `--csv PATH`
continues to write to that exact path. Passing `--no-csv` explicitly disables
the CSV writer, file, and CSV-only parent-directory creation; it is mutually
exclusive with `--csv`.

CSV output is a Meters-specific artifact. `--streaming --json` selects
run-bound Streaming and disables CSV unless `--csv PATH` is explicit.
`--streaming --no-csv` is also valid; format options do not enable saving.
Without Streaming, use `--no-csv --status-format jsonl` when the Orchestrator
owns persistence. JSONL alone does not change the CSV default.

Streaming covers existing acquisition workflows subject to Core capability and
live-support checks; it does not require endless measurement. Core emits
active before samples and ended after tail handling, before summary.
`wait-ready` still checks the control endpoint. Some modes perform additional
readiness observations; an observation failure terminates the run using
existing finalization. See the [Worker contract](../contracts/meters-worker-contract.md#optional-run-bound-streaming)
for mode boundaries, I/O behavior, validation requirements, and error policy.

The `full` layout fields (in the original order) are:

| Field | Description |
| --- | --- |
| `timestamp_utc_plus_8` | UTC+8 timestamp when the sample was read, serialized as ISO 8601 with a `+08:00` offset. |
| `measurement_type` | Selected measurement type, such as `current_dc`, `voltage_dc`, `voltage_dc_ratio`, `current_ac`, `voltage_ac`, `frequency`, `period`, `resistance_2w`, or `resistance_4w`. |
| `value` | Measured value. |
| `unit` | Unit, `A` for current, `V` for voltage, `ratio` for DCV Ratio, `Hz` for Frequency, `s` for Period, and `Ohm` for resistance. |
| `trigger_id` | UUID assigned to the trigger event. |
| `trigger_source` | `software`, `timer`, `hardware`, `immediate`, `immediate-custom`, `software-custom`, or `external-custom`. |
| `trigger_metadata` | JSON object string from `send-command --arguments-json`, or `{}`. |
| `measurement_metadata` | JSON object string for measurement-specific context, or `{}`. DCV Ratio can include signal/reference voltage fields from `DATA2?`. |
| `resource_id` | VISA resource used for the run. |
| `status` | Sample status, currently `ok` for successful captures. |

## Troubleshooting

- If `.\.venv\Scripts\meters-tool.exe` is missing, first rerun the ordinary
  [README Install](../../README.md#install) flow with
  `uv sync --all-extras --link-mode=copy`. If the wrapper is still missing after
  ordinary sync, use:

  ```powershell
  uv sync --all-extras --link-mode=copy --reinstall-package meters-tool
  ```

  This recreates the console wrapper without requiring pip.
- If PowerShell activation is blocked, keep using explicit
  `.\.venv\Scripts\python.exe` or `.\.venv\Scripts\meters-tool.exe`
  commands instead of activating the environment.
- If no VISA resources appear, confirm the VISA runtime is installed and the
  instrument is visible in the vendor connection utility.
- If a measurement or query receives an unexpected identity-like response,
  responses appear mismatched or shifted between commands, or instrument state
  changes unexpectedly during a run, first check whether another Meters CLI,
  WebUI, worker, test process, or external VISA application is accessing the
  same physical instrument. Stop the competing controller before investigating
  other causes.
- If `list-resources` shows stale cached resources, run `list-resources --live-only`
  to hide stale entries. Use `list-resources --verify` when you need to inspect
  stale-resource errors.
- If the CLI says it cannot open the CSV output file, close the file in Excel
  or any other program, or choose a different `--csv` path.
- If `--auto-range off` is used, `--range` or `--current-range` is required.
- If `--dcv-input-impedance` is used with anything other than
  `--measurement voltage-dc` or `--measurement voltage-dc-ratio`, the CLI
  rejects the command.
- If external trigger edges are missed with high accuracy DC/resistance
  settings, try `--nplc 1.0 --auto-zero off` before changing trigger behavior.
- If a long-running Windows console appears frozen, make sure QuickEdit/text
  selection is not pausing the terminal.

