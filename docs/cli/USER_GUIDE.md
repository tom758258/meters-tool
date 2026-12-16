# Meters Tool CLI User Guide

This guide is for operators who receive the built CLI executable or an
already-installed `meters-tool` command and use it to record measurements
from a supported digital multimeter. It focuses on the normal measurement workflow and common settings.

## Choose Your Interface

The Windows release offers three operator-facing executables. All share the same measurement Core; Browser WebUI and Desktop present the same graphical workflow.

| Executable | Interface | Best for |
| --- | --- | --- |
| `meters-tool.exe` | CLI commands | Terminal use, scripts, and automation |
| `meters-tool-webui-launcher.exe` | Browser WebUI | Graphical operation in a local browser |
| `Meters Tool.exe` | Desktop | Graphical operation in an application window |

This guide covers `meters-tool.exe`. For graphical operation, open `meters-tool-webui-launcher.exe` (Browser WebUI) or `Meters Tool.exe` (Desktop) in the extracted release folder, then use that interface's `Help` to open its bundled offline guide.

## Start The CLI

For a release build, extract `meters-tool-<version>-windows-x64.zip`, open
PowerShell in the extracted `meters-tool-<version>` folder, and check the CLI:

```powershell
.\meters-tool.exe --version
```

The executable name remains unversioned inside the versioned bundle folder.

## Open The User Guide

The release CLI can open its bundled offline User Guide in the default browser:

```powershell
.\meters-tool.exe user-guide
.\meters-tool.exe user-guide --lang en
.\meters-tool.exe user-guide --lang zh-TW
```

The default guide language is English. Use `--lang zh-TW` for Traditional
Chinese. The guide is bundled with the CLI and does not require an online
documentation site. For exact command options, accepted values, ranges, or
defaults, use `.\meters-tool.exe <command> --help`.

## Check Settings Without Hardware

Before a first live run, you can check the same request without controlling a
physical instrument.

Use `--dry-run` to validate the request and print the execution plan without
starting acquisition or performing live VISA I/O. Supply `--model 34460A` or
`--model 34461A` when the resource does not identify a simulator model.

Use `--simulate` with a deterministic simulator resource such as
`SIM::34461A` to exercise the acquisition workflow without real hardware.
Simple simulation may omit `--max-samples` with or without `--streaming` to
continue until Stop, or specify it to end naturally after that many readings.
There is no hidden sample cap. Arrange a bounded Stop when trying an infinite
run. Use Ctrl+C interactively or the existing Stop command; consume stdout
continuously for automated runs.

External simulation automatically generates virtual triggers at an internal
cadence after arming; no manual trigger injection or interval setting is needed.
External Custom generates `sample_count` readings per virtual trigger. Finite
runs plan `trigger_count` triggers; infinite runs continue until Stop
and still require `--allow-buffer-overflow-risk`. Reading-memory limits and
overflow monitoring still apply. Simulation does not validate real External
trigger edge timing. WebUI/Desktop follow the same Simple simulation count
rule without Streaming.

For example:

```powershell
.\meters-tool.exe start-trigger-record `
  --resource SIM::34461A `
  --simulate `
  --measurement voltage-dc `
  --trigger-mode immediate `
  --max-samples 3 `
  --no-csv
```

Dry-run and simulation are useful setup checks, but neither is evidence that a
real instrument and connection scope have been validated.


## First Live Run

Use this flow when checking a new computer, VISA runtime, connection, or
instrument setup.

Before a real live run, ensure no other Meters CLI, WebUI, worker, test
process, or external VISA application is controlling the same physical
instrument. Concurrent control can interfere with SCPI responses or instrument
state. Meters Tool does not enforce this with an automatic lock.

1. Turn on the Keysight 34460A or 34461A and connect it to the computer.
2. List resources that currently answer `*IDN?`:

```powershell
.\meters-tool.exe list-resources --live-only
```

3. Copy the resource string for the instrument and set it once for this
   PowerShell session:

```powershell
$env:METER_RESOURCE = "USB0::...::INSTR"
```

   The value can be any live VISA resource returned by discovery, including
   USB or TCPIP/LAN resources.

4. Run one bounded immediate-mode sample:

```powershell
.\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --measurement voltage-dc `
  --trigger-mode immediate `
  --max-samples 1 `
  --csv ".\data\cli_smoke.csv"
```

5. Confirm the command exits, the CSV file exists, and the CSV has one data
   row.
6. Compare the CSV value with the front-panel reading before trusting longer
   captures.

### Explicit resource selection

Use an explicit `--resource` value for live acquisition. Passing
`"$env:METER_RESOURCE"` still gives the CLI an explicit resource; do
not rely on a script or unattended workflow to guess which instrument should be
used.

### Model detection and expected model

Live starts auto-detect 34460A or 34461A from the connected instrument IDN when
`--model` is omitted. Add `--model 34460A` or `--model 34461A` only when Start
must require that IDN match; a live mismatch fails before setup, and the
selected model never overrides the IDN-selected profile. `--model` also accepts
the stable IDs `keysight-34460a` and `keysight-34461a`. In live mode, any
model value remains an expected-model guard and does not unlock another support
scope. Dry-run and simulate commands use the selected model profile and need
`--model` unless the resource is the deterministic simulator resource
`SIM::34460A` or `SIM::34461A`. Model names are normalized and validated by Core
profile logic, so unknown models fail with a clear validation error.

## Live Support Scope Reminder

A VISA resource that answers `*IDN?` or appears in `list-resources` is not by
itself Product-open for every model and transport/backend combination. Model,
transport, backend, measurement, and trigger support are exact and must match
Core policy. Unsupported combinations fail closed instead of being unlocked by
`--model` or a scan result.

For the exact current support matrix, see [Supported Models](../core/supported-models.md).

By default, the CLI uses the computer's System VISA runtime, such as Keysight
IO Libraries Suite or NI-VISA. Use `--visa-library "@py"` to select the bundled
PyVISA-py backend for 34461A TCPIP, including in the Windows executable.
Backend selection does not change or expand Product support.

## Read The SCPI Error Queue

Use an explicit VISA resource on a supported connection. Stop any measurement
on the instrument and make sure you have exclusive control before querying.

```powershell
.\meters-tool.exe read-errors --resource "<VISA_RESOURCE>" --max-reads 20
```

Each `SYST:ERR?` query removes one queued error. The command stops at the
first No error reply or at the read limit, which defaults to 20. If the
limit is reached with an error reply, the queue may still contain errors.
Use `--json` for one structured result and `--visa-library @py` when your
connection uses PyVISA-py.

Use `.\meters-tool.exe read-errors --simulate --model 34461A` to read a
simulated queue or `.\meters-tool.exe read-errors --dry-run --model 34461A`
to preview the
queries without connecting to an instrument.

## Choosing A Measurement

Choose the measurement type that matches the instrument wiring and the signal
being measured:

- `voltage-dc`: DC voltage.
- `voltage-dc-ratio`: DC voltage ratio.
- `current-dc`: DC current.
- `voltage-ac`: AC voltage.
- `current-ac`: AC current.
- `frequency`: signal frequency in Hz.
- `period`: signal period in seconds.
- `resistance-2w`: 2-wire resistance.
- `resistance-4w`: 4-wire resistance.

Confirm the input terminals before measuring current or 4-wire resistance.
For AC, Frequency, and Period modes, run a low-risk smoke test and compare the
CSV value with the front-panel reading before using the setup for longer
captures.

## Choosing A Trigger Mode

Choose the trigger mode by deciding **what starts a capture** and whether you
need a simple reading workflow or a buffered custom acquisition.

| Mode | Use it when | Capture behavior |
| --- | --- | --- |
| `immediate` | The run should begin taking readings as soon as it starts. | Simple readings; bound the run with `--max-samples` unless continuous capture is intentional. |
| `software` | An operator or another process should decide when each reading is taken. | Waits for accepted software trigger commands. |
| `external` | A fixture, DUT, PLC, or other hardware signal should synchronize readings. | Waits for physical external trigger edges. |
| `immediate-custom` | The run should immediately acquire a defined batch into instrument reading memory. | Buffered custom acquisition. |
| `software-custom` | Each accepted software trigger should start a defined buffered acquisition. | Buffered custom acquisition controlled by software triggers. |
| `external-custom` | Each physical trigger event should drive a defined buffered acquisition. | Buffered custom acquisition controlled by external trigger edges. |

For the simplest workflow, use `--trigger-mode immediate` and add
`--max-samples`.

For manual software triggering, start a `software` or `software-custom` run
in one terminal and send triggers from another:

```powershell
.\meters-tool.exe send-command
```

Software mode can also trigger automatically on a timer. Timer capture is not a
separate `--trigger-mode timer` value: use `--trigger-mode software` together
with `--timer-interval-s`. For example, this takes one software-triggered
reading every second and stops after 60 readings:

```powershell
.\meters-tool.exe start-trigger-record `
  --resource "$env:METER_RESOURCE" `
  --measurement voltage-dc `
  --trigger-mode software `
  --timer-interval-s 1 `
  --max-samples 60
```

### Custom / Buffered Trigger Modes

The three `*-custom` modes are for buffered acquisition rather than the simple
`--max-samples` workflow. Finite runs require both `--trigger-count` and
`--sample-count`.

The planned number of readings is:

```text
trigger count x sample count
```

For example, `--trigger-count 10 --sample-count 100` plans 1000 readings.
`--max-samples` is not used with custom modes.

`--buffer-drain-size` controls how many buffered readings are requested from
instrument reading memory at a time. Leave it unset unless the test procedure
needs a specific drain size.

#### Memory limits and data-loss risk

If `trigger count x sample count` exceeds the model reading-memory size, Core
requires explicit `--allow-buffer-overflow-risk` acknowledgement before the
custom run can start. That acknowledgement does **not** increase instrument
memory or remove the buffer-drain hard limit. The current reading-memory limits
are 10000 readings for 34461A and 1000 readings for 34460A; see
[Supported Models](../core/supported-models.md) for exact current limits and
support scope.

**Allowing buffer overflow risk explicitly accepts possible irreversible data
loss; it does not guarantee complete data.** Even when the total exceeds reading
memory, timely draining may still capture all readings. If acquisition fills
memory faster than it is drained, readings may be lost.

#### Finite and infinite acquisition

For an unbounded Custom run, use `--trigger-count-infinite` instead of
`--trigger-count`, together with `--allow-buffer-overflow-risk`, then stop the
run explicitly. Overflow monitoring is enabled
automatically. Monitoring is optional for finite Custom runs; use
`--monitor-overflow` to observe overflow, or `--stop-on-overflow` to enable
monitoring and stop when overflow is detected. Monitoring cannot recover lost
readings. A detected overflow,
monitoring failure, or incomplete final drain makes the final summary
unsuccessful. Check `overflow_detected`, `final_drain_complete`, and
`data_integrity` before trusting the CSV.

#### When samples are missing

**A finite Custom run may keep waiting for missing samples after all planned
triggers finish if overflow has lost readings.** The Worker may still be
responsive and accept the existing Stop command; waiting does not necessarily
mean it has crashed. If progress stops below the expected count, use Stop and
review the result.

#### Checks before using data

Without monitoring, `overflow_detected=null` means there is no monitoring result,
not that overflow or data loss did not occur. After an early Stop without
monitoring, `summary.ok=true` and process exit code `0` can accompany an incomplete
capture. Compare `captured` with `expected_readings`, and check `stop_reason`,
`data_integrity`, `overflow_detected`, `final_drain_complete`, `summary.ok`, and the
process exit code before using the data.

These precautions apply to simulated and live runs. Simulator behavior does not
establish that the same waiting behavior occurs on a physical instrument.

#### External triggers

For live runs, use `external` or `external-custom` only when the physical trigger signal is
connected and the operator understands the trigger edge and delay settings.
Hardware trigger timeout is a protective re-arm condition, not automatically a
failed measurement.

## Common Settings

### Connection and Output

| Parameter | Default / recommendation | Description |
| --- | --- | --- |
| `--resource` | Required for a run | The VISA address of the instrument. |
| `--visa-library` | System VISA | Selects the VISA backend; pass `"@py"` for supported 34461A TCPIP sessions. |
| `--csv`, `--no-csv` | Timestamped CSV under `data` (outside Streaming) | Output file path, or disable CSV output for the run. |
| `--max-samples` | Unset (no bound) | Bounds simple runs; use it for smoke tests and validation. |

Notes:

- Use a `--resource` value returned by `list-resources --live-only` or a known
  operator-provided resource. In PowerShell examples, set
  `$env:METER_RESOURCE` once and pass `--resource "$env:METER_RESOURCE"` so
  copied commands continue to use the selected instrument.
- Selecting a backend does not unlock unsupported models, transports,
  measurements, or other Product support.
- An explicitly empty or whitespace-only `--csv` path is rejected with exit
  code `2` before connecting or creating files, including dry-run. Use an
  explicit path when you need predictable file locations. `--csv` and
  `--no-csv` cannot be combined. The default CSV format is `data`; choose
  `--csv-format full` for the original ten columns, and optionally add
  `--csv-time-columns elapsed,delta`.

### Resource Discovery

`list-resources` is a separate discovery command, not a run setting:

| Parameter | Default / recommendation | Description |
| --- | --- | --- |
| `list-resources --verify`, `--live-only` | Plain listing | Opens discovered VISA resources and queries `*IDN?`; `--live-only` implies verification and hides stale entries. |

ASRL/RS-232 verification uses a short bounded timeout so a stale serial entry
does not block later USB or TCPIP resources. The serial termination options
`--serial-read-termination` and `--serial-write-termination` are CLI discovery
compatibility settings for ASRL verification only; they are not acquisition
settings.

### Measurement Settings

| Parameter | Default / recommendation | Description |
| --- | --- | --- |
| `--auto-range` | `on` | Lets the instrument choose the range; keep enabled unless the setup requires a fixed range. |
| `--range` | Unset | Manual range when Auto Range is disabled; choose a range that safely covers the expected signal. |
| `--nplc` | `1.0` | Integration time for DC and resistance measurements; higher values are slower and can be more stable. |
| `--auto-zero` | `on` | Offset handling for supported DC and resistance measurements; can improve accuracy but may slow readings. |
| `--ac-bandwidth-hz` | AC: unchanged; Frequency/Period: `20` Hz | Applies to AC voltage, AC current, Frequency, and Period. |
| `--gate-time-s` | `0.1` second | Frequency and Period only; choose `0.01`, `0.1`, or `1` second. |
| `--freq-period-timeout` | `auto` | Frequency only; keep `auto` unless the procedure requires the `1s` behavior. |
| `--current-terminal` | Unset | Current input terminal; match it to the physical terminal used on the instrument. |
| `--dcv-input-impedance` | `default` | DC voltage and DC voltage ratio only. |
| `--vm-comp-slope` | Unset (unchanged) | Rear-panel VM Comp output pulse slope; use `pos` or `neg` only when the setup uses that output. |

Measurement notes:

- AC, Frequency, and Period modes accept only the neutral `--nplc` default
  because they do not write NPLC SCPI.
- Auto Zero exceptions: DCV ratio accepts only the default/on behavior;
  4-wire resistance, AC, Frequency, and Period modes do not write Auto Zero
  SCPI; `--auto-zero once` is valid only with DC current, DC voltage, and
  2-wire resistance.
- Period does not send a timeout command; specifying
  `--freq-period-timeout` with Period is rejected.
- Current terminal pairing: the 34460A rejects `--current-terminal`
  selection. On the 34461A, the 10 A range requires `--current-terminal 10`,
  and `--current-terminal 10` is valid only with the 10 A range.
- `--dcv-input-impedance default` leaves the current instrument setting
  unchanged, `10m` selects 10 MOhm, and `auto` enables the instrument
  automatic/high-impedance behavior. Keep `default` unless the measurement
  procedure requires another input impedance.

### Trigger Settings

| Parameter | Default / recommendation | Description |
| --- | --- | --- |
| `--hw-trigger-delay-s`, `--hw-trigger-slope` | `0` s, `neg` | External trigger delay and physical trigger edge; match both to the connected trigger source. |
| `--sw-min-interval-ms`, `--sw-queue-max` | `0`, `0` (defaults) | Software-trigger throttling and queued-trigger limit for manual software-triggered runs. |
| `--trigger-timeout-ms` | `10000` | How long trigger workflows wait before the protective timeout path is used. |

Leave the software-trigger limits at their defaults unless the trigger
producer or test procedure needs explicit throttling or queue control. A
software trigger can also carry metadata; metadata is recorded with the
trigger/sample output and is useful for labels such as DUT, batch, or step
identifiers. Increase `--trigger-timeout-ms` only when the measurement setup
intentionally waits longer.

For command options and CLI-level accepted values, ranges, and defaults, run
`.\meters-tool.exe <command> --help` (for example,
`.\meters-tool.exe start-trigger-record --help`).
Model-specific support and limits remain subject to Core validation and the
Supported Models scope described above.

## Streaming For Automation

Use `--streaming --json` (or `--streaming --status-format jsonl`) for a
run-bound stream of measurement events and lifecycle status. Streaming is off
by default and requires JSONL. Each Worker runs one acquisition, retaining
the selected mode's trigger and stop behavior. Existing instrument support
limits still apply.

Streaming does not write CSV unless you explicitly pass `--csv PATH`.
`--streaming --no-csv` is also accepted; CSV format options alone do not enable
saving. The Orchestrator can display or save the received Sample Events.

For infinite simulation, use the existing `.\meters-tool.exe stop --port PORT --json`
command (with the port reported by Ready), or Ctrl+C for an interactive run.
Simple Immediate simulation keeps its acquisition pace; consume stdout
continuously and avoid retaining an unlimited list of samples. External Custom
infinite simulation uses one armed acquisition until Stop, with no finite
automatic re-arm cycle. Stop prevents new virtual triggers; retained buffered
readings may still appear before Ended during normal final drain.

`ready` means the control endpoint is available. `active` reports the selected
mode's acquisition readiness; it does not promise remaining measurement time.
Some modes issue an additional readiness query, whose failure stops the run
and performs existing safe finalization. After `ended` and summary, continue
reading until process exit and check the reported outcome.

## CSV Output

CSV is enabled by default outside Streaming. The `data` layout writes `timestamp_utc_plus_8,value,unit`.
Choose `--csv-format full` to preserve the original ten fields, including metadata.
After a smoke run, check the CSV for:

- at least one data row;
- expected `value`;
- expected `unit`;
- `measurement_type` and `trigger_source` when using `full`;
- a value that matches the front panel closely enough for the test setup.

A one-sample CSV may look like this (illustrative values, not an instrument result):

```csv
timestamp_utc_plus_8,value,unit
2026-01-01T12:00:00+08:00,1.234,V
```

The header identifies the timestamp, reading, and unit. One data row confirms that a reading was recorded; compare the value with the instrument front panel before trusting the measurement.

The CSV is flushed after each captured sample, so completed rows should be
available even during longer runs.

Optional `elapsed_s` and `delta_t_s` represent PC CSV Writer monotonic receipt
time in seconds with three decimals. The first elapsed is `0.000` and the first
interval is blank. Samples from one buffered fetch share a time; this is not the
instrument's ADC sampling interval.
## Stop A Run

For bounded validation runs, prefer `--max-samples` so the run stops by itself.

For a running worker, use one of these stop paths:

- press `q` in the recording terminal;
- press `Ctrl+C` or `Ctrl+Break`;
- run the stop command from another terminal:

```powershell
.\meters-tool.exe stop
```

After stopping, confirm the command exits cleanly and the CSV contains the
expected rows.

## Common Problems

- **Symptom:** `meters-tool.exe` is missing. **Check:** fully extract the ZIP,
  open the versioned release folder, and confirm that `meters-tool.exe`
  exists there.
- **Symptom:** `list-resources` shows stale resources. **Check:** use
  `list-resources --verify` to see which resources answer and why others
  failed, or `--live-only` when you only want resources that answered
  `*IDN?`. If an ASRL/RS-232 resource reports a termination-related stale
  result, retry discovery with `--serial-read-termination` or
  `--serial-write-termination`; those options only affect ASRL verification.
- **Symptom:** no live resource is found. **Check:** instrument power, USB/LAN
  connection, VISA driver visibility, and whether another program is holding
  the instrument.
- **Symptom:** a run is blocked before opening the instrument. **Check:** read
  the validation error and adjust the option it names; the CLI validates
  common settings before live I/O.
- **Symptom:** a hardware trigger run appears to wait. **Check:** the physical
  trigger signal, slope, delay, and timeout. Missing trigger edges can make
  the run wait or re-arm according to the configured timeout behavior.
