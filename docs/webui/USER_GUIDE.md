# Meters Tool WebUI / Desktop User Guide

This guide is for operators who use either `Meters Tool.exe` or
`meters-tool-webui-launcher.exe` to record measurements from a supported digital
multimeter. Both provide the same local acquisition interface and normal
measurement workflow.

## Choose Your Interface

The Windows release offers three operator-facing executables. All share the same measurement Core; Browser WebUI and Desktop present the same graphical workflow.

| Executable | Interface | Best for |
| --- | --- | --- |
| `meters-tool.exe` | CLI commands | Terminal use, scripts, and automation |
| `meters-tool-webui-launcher.exe` | Browser WebUI | Graphical operation in a local browser |
| `Meters Tool.exe` | Desktop | Graphical operation in an application window |

This guide covers Browser WebUI and Desktop. For CLI instructions, open PowerShell in the extracted release folder and run `.\meters-tool.exe user-guide --lang en` to open the bundled offline CLI guide.

## What the WebUI / Desktop Interface Does

Meters Tool provides the same local acquisition interface either in the Electron
Desktop application window or in a normal browser through the WebUI launcher.
It can:

- Find connected VISA instruments.
- Start one measurement run at a time.
- Record readings to a CSV file.
- Show the latest reading and recent readings while the run is active.
- Send a software trigger when the selected trigger mode needs it.
- Stop the current run and open the completed CSV file.

The WebUI runs on the same Windows computer that has access to the instrument.
It is not a cloud service.

## Choose Desktop or Browser WebUI

### Desktop Application

For a release build, extract `meters-tool-<version>-windows-x64.zip`, open the
extracted `meters-tool-<version>` application directory, and double-click:

```text
Meters Tool.exe
```

Desktop opens the shared WebUI inside the application window. No separate WebUI
Launcher is required, no port selection is required, and no manual browser URL
is required. After startup, use the same Screen Overview and workflow documented
below.

### Browser WebUI

For a release build, extract `meters-tool-<version>-windows-x64.zip`, open the
`meters-tool-<version>` folder, and double-click:

```text
meters-tool-webui-launcher.exe
```

The executable name remains unversioned inside the versioned bundle folder.

The launcher starts automatically. It begins at port `8767`, tries up to 100
local ports when needed, waits until the WebUI is ready, and then opens the
browser at the port it actually bound. Another running Meters Tool WebUI is
treated as a port owner and is not reused.

During normal startup no port window or Start action is required. After startup,
a small launcher window shows the running URL and `Quit`. Use `Quit` when you
are done so active-run cleanup can finish before the local server closes.

Automatic search skips only ports that are already occupied or whose bind
Windows refuses for permission reasons; any other bind error ends startup
immediately with a `Start failed` message. Only when all automatic candidates
are skipped that way does the full port window appear, with a
`Use default port 8767` checkbox (re-checking it resets the port to `8767`),
the URL, `Start`, and `Quit`. Enter another port from `1` through `65535` and
click `Start`. Each manual retry tries only that port once and leaves the
window open if it fails. If the launcher was started with a fixed port that
conflicts, it shows the error and then exits and its window closes; start it
again with a different port.

If the browser does not open automatically, open this address manually:

```text
http://127.0.0.1:8767/
```

The actual port may be higher; use the URL shown in the launcher window.

## Screen Overview

WebUI and Desktop share the same local acquisition interface.

| Area | Purpose |
| --- | --- |
| `Appearance`, `Language`, `Help` | Top-right toolbar controls for theme, language and offline Help. |
| `Device / Resource` | Instrument address, resource scanning, supported devices and model selection. |
| `Run Setup` | Measurement, trigger mode and sample limits. |
| `Output Settings` | CSV enablement, path, format and time columns. |
| `Measurement options` | Range, integration time and other measurement settings. |
| `Trigger options` | Timer, software and hardware trigger settings. |
| `Live data` | Latest reading, trend, recent samples, sample details and run metrics. |
| `Status` | Run log, results and diagnostic details. |

Device / Resource is expanded by default and can collapse to a summary identifying the execution mode. Use `Scan Device` to find a live device and the `Device options` gear to select the execution mode and model.

`Supported devices` shows connection coverage derived from Core capability and support metadata. For exact model, connection and feature limits, see [Supported Models](../core/supported-models.md).

## Language

The top-right appearance and language controls are labeled settings. Use the
globe-and-text button to switch between English and Traditional Chinese. The
button names the current language: English shows `English`, and Traditional
Chinese shows `繁體中文`. Its screen-reader label describes the destination
language.

The first page load uses a valid saved locale when available, then the browser
language, then English. Manual choices are saved under
`meters-tool.webui.locale`; browser detection is not saved automatically.
Switching is immediate and does not reload the page or contact a runtime API.
The current form values, active run, panels, status log, Live data selection,
chart settings, resource scan, and support summary remain in place. Unknown
diagnostic text remains unchanged.

In Traditional Chinese, the Measurement options control displays
`自動量程（Auto range）`; summaries use the shorter `自動量程`. Optional markers
stay beside their field titles at ordinary desktop widths, including AC filter
and Current terminal, and wrap naturally on very narrow screens.

## Help

Click `Help` in the top-right toolbar. In Browser WebUI, the bundled User Guide
opens in a new browser tab. In Desktop, it opens in the system default browser.
The guide follows the currently selected WebUI language, and both entry points
use the same underlying Help content. Change the WebUI language before opening
Help when a different language is wanted.

## Theme

Use the theme button beside the language button to cycle through `System`,
`Light`, and `Dark`. `System` follows the browser or operating-system color
scheme and updates when that setting changes. The selected preference is saved
for the interface and restored on later browser visits or Desktop starts.
Switching theme is immediate and does not reload the page or reset the current
form, run, Live data, or status.
In Electron Desktop, `System` also keeps the native window UI aligned with the
operating-system appearance. Selecting `Light` or `Dark` applies that preference
to the native window UI as well, and Desktop restores it on later starts.

## Choosing an Execution Mode

Open `Device options` and choose one `Execution mode`:

| Mode | Purpose | Instrument connection |
| --- | --- | --- |
| `Real` | Live measurement, trigger, acquisition, CSV and Stop. | Uses the configured VISA resource, with scan, identity check and cleanup. |
| `Simulate` | Complete deterministic simulated runtime, including Live data, chart, statistics, Stop and CSV. | Does not use or query real VISA hardware. |
| `Dry-run` | Validate and display a plan without acquisition. | No active run, real VISA I/O or Live data samples. |

- Simulate requires selecting 34460A or 34461A under `Simulation model`.
- In Simulate with a non-custom trigger mode, leave `Max samples` blank to run until Stop, or enter a count to end naturally after that many readings. No hidden sample cap is applied. In Custom modes `Max samples` is hidden; the reading count is Trigger count x Sample count.
- Dry-run requires a `Planning model`. `Start` changes to `Preview plan`; the plan appears in Status details. Previewing clears samples left on screen by an earlier run.

Execution mode is page-local and cannot be changed while a Start, Preview, or Error Queue request is pending or a run is active. Reloading always returns to Real. Simulation and dry-run are useful no-hardware checks, not live-hardware validation evidence.

## First Run

Use this flow for a basic immediate measurement:

Before a real live run, ensure no other Meters CLI, WebUI, logger, test
process, or external VISA application is controlling the same physical
instrument. Concurrent control can interfere with SCPI responses or instrument
state. Meters Tool does not enforce this with an automatic lock.

1. Turn on the Keysight 34460A or 34461A and connect it to the computer.
2. Start Desktop or the Browser WebUI.
3. Click `Scan Device`.
4. Select or copy the detected VISA resource into `VISA resource`.
5. Leave `Expected model` in `Device options` on Auto-detect unless you need to
   require 34460A or 34461A.
6. Choose `Measurement`, such as `DC voltage` or `DC current`, to match the instrument wiring.
7. Keep `CSV output` checked and choose the CSV location. Use `Select` to pick
   a folder and generate a timestamped CSV path. Clear `CSV output` only when
   no CSV file is wanted.
8. Explicitly select `Immediate` in `Trigger mode` and set a small `Max samples` limit.
9. Review the highlighted settings.
10. Click `Start`.
11. Watch `Sample`, `Status`, and `Live data`.
12. Click `Stop` when the run should end.
13. For a CSV-enabled run, click `Open CSV` after it stops.

Only one run can be active at a time. Starting a new run clears the displayed
recent samples from the previous run.

## Read the SCPI Error Queue

1. For a live query, select or enter a `VISA resource`.
2. Open the `Device options` gear and choose the `VISA Backend`, `Execution mode` and model as needed.
3. Under `SCPI Error Queue`, set `Max reads` (default 20).
4. Click `Read Error Queue`.
5. Check the summary in `Status`; open `Show Details` for error codes, messages and the full result.

**Note:** Each query removes one queued error. Reading stops at the first No error reply or at the limit. If the last reply is an error, the queue may still contain errors.

Run the diagnostic between measurements. In Simulate or Dry-run, select a supported model to read a simulated queue or preview queries without connecting to an instrument.

## Choosing a Trigger Mode

Choose the trigger mode by deciding **what should start a capture** and whether
you need simple readings or a buffered custom acquisition.

| Mode | Use it when | What happens |
| --- | --- | --- |
| `Immediate` | The run should start taking readings as soon as Start is pressed. | Simple readings controlled by the run sample limit. |
| `Software` | An operator should decide when each reading is taken, or a timer should send software triggers. | Manual `Trigger` button when Timer trigger is off; scheduled software triggers when Timer trigger is on. |
| `External` | A fixture, DUT, PLC, or other hardware signal should synchronize readings. | Simple readings on each external trigger (see External triggers below). |
| `Immediate custom` | Start should immediately acquire a defined batch into instrument reading memory. | Buffered custom acquisition. |
| `Software custom` | Each WebUI software trigger should start a defined buffered acquisition. | Buffered custom acquisition controlled by the `Trigger` button. |
| `External custom` | Each external trigger event should drive a defined buffered acquisition. | Buffered custom acquisition per external trigger (see External triggers below). |

The selector also displays the canonical mode value, for example `Immediate custom (immediate-custom)`. Immediate mode is the simplest first-run choice. For exact live scope, see [Supported Models](../core/supported-models.md).

### Software Trigger Controls

In `Software` mode with `Timer trigger` cleared, click `Trigger` after the run
starts to send each software trigger. Turning on `Timer trigger` changes the
workflow to scheduled software triggers; set `Timer interval s` to the desired
interval. Timer is part of Software mode, not a separate trigger mode.

For manual software-triggered modes, `SW min interval ms` can limit how quickly
software triggers are accepted, and `SW queue max` limits queued trigger work.
Leave these at their defaults unless the trigger producer or test procedure
requires explicit throttling or queue control.

`Trigger metadata JSON` attaches an optional JSON object to a manual software
trigger. For example:

```json
{"batch":"A1"}
```

Use metadata for labels such as DUT, batch, or test step. It is trigger metadata,
not an instrument command or script.

### Custom / Buffered Trigger Controls

Selecting any `* Custom` mode shows `Trigger count`, `Sample count`,
`Buffer drain size`, and `Allow buffer risk`.

`Trigger count` is the number of instrument trigger events in the custom
sequence. `Sample count` is the number of readings taken for each trigger. The
planned reading count is therefore:

```text
trigger count x sample count
```

For example, Trigger count `10` and Sample count `100` plan 1000 readings.

`Buffer drain size` controls how many buffered readings are requested from
instrument reading memory at a time. Leave it at the default unless the test
procedure requires a specific drain size.

#### Memory limits and data-loss risk

If the planned reading count exceeds the selected model's reading memory,
`Allow buffer risk` is the explicit acknowledgement required to proceed. It does
**not** increase the instrument memory or remove the buffer-drain hard limit.
The current reading-memory limits are 10000 readings for 34461A and 1000
readings for 34460A. See [Supported Models](../core/supported-models.md) for
exact current support and limits.

**Allow buffer risk explicitly accepts possible irreversible data loss; it does
not guarantee complete data.** Even when the total exceeds reading memory,
timely draining may still capture all readings. If acquisition fills memory
faster than it is drained, readings may be lost.

#### Finite and infinite acquisition

`Infinite trigger count` keeps a Custom run active until Stop is requested or
an error occurs. It requires selecting `Allow buffer risk` to acknowledge the
buffer overflow risk and
enables overflow monitoring automatically. Monitoring is optional for finite
Custom runs; `Monitor overflow` observes overflow, and `Stop on overflow` enables
monitoring and stops when overflow is detected. Monitoring cannot recover lost
readings. The status panel shows monitoring, overflow, final
drain, and data integrity while the run progresses and after it stops. Review
those fields before relying on the CSV.

#### When samples are missing

**A finite Custom run may keep waiting for missing samples after all planned
triggers finish if overflow has lost readings.** The Worker may still be
responsive and accept the existing `Stop` button; waiting does not necessarily
mean it has crashed. If `Sample` stops below the expected count, use `Stop`
and review Status details.

#### Checks before using data

Without monitoring, `overflow_detected=null` means there is no monitoring result,
not that overflow or data loss did not occur. After an early Stop without
monitoring, a successful Worker summary (`summary.ok=true`) and process exit code
`0` can accompany an incomplete capture. In Status details, compare `captured`
with `expected_readings`, and check `stop_reason`, `data_integrity`,
`overflow_detected`, and `final_drain_complete` before using the data. Buffer-risk
warnings are available in the existing Status details; Dry-run shows them in
the preview plan's `notes`.

These precautions apply to `Simulate` and `Real`. Simulator behavior does not
establish that the same waiting behavior occurs on a physical instrument.

#### External triggers: real and simulated

In `Real` mode, use External or External Custom only when a physical trigger
signal is connected and configured for the instrument. `HW slope` selects the physical
edge, `HW delay s` waits after the edge before measurement, and `Trigger
timeout` controls the protective wait/re-arm path. A hardware trigger timeout
is not automatically a failed measurement.

In `Simulate` mode, supported External modes use Core Simulator automatic
virtual triggers. No physical trigger connection, manual trigger injection, or
Simulation Trigger Interval setting is needed. External Custom generates
`sample_count` readings per virtual trigger. WebUI simulation keeps its existing
non-streaming execution. These virtual triggers do not validate physical
External edge timing.

Do not change trigger timing, trigger delay, NPLC, Auto range, Auto Zero, VM
Comp, or current terminal settings unless the measurement setup requires it and
the operator understands the effect on the instrument.

## Settings Reference

The WebUI checks settings before starting a run. If `Start` is blocked, read
the Status log and adjust the field it names.

### Device and Resource

| Setting | Purpose |
| --- | --- |
| `VISA resource` | Instrument address for the run |
| `VISA Backend` | Communication backend for scan, verification and Start |
| `Live resource` | Last scan result used to identify and select a responding device |
| `Expected model` | Optional model check in Device options |

#### Select an instrument

Prefer a resource found by `Scan Device`, or manually enter a known resource supplied by the operator or test procedure. Use `Live resource` to confirm which instrument answered before selecting or copying it. Do not guess a resource when more than one instrument may be connected.

#### Choose a VISA backend

| Backend | Runtime | Connection summary |
| --- | --- | --- |
| System VISA (default) | Installed VISA runtime required | 34460A USB; 34461A USB or LAN/TCPIP |
| PyVISA-py (`@py`) | Bundled | 34461A LAN/TCPIP only |

Choose the backend in `Device options` (gear). The choice applies to Scan Device, resource verification and Start in WebUI and Desktop. System VISA never silently falls back to `@py`. USB with `@py`, 34460A TCPIP and other backends are unsupported.

Changing backend clears the previous scan and resource address; scan again or enter a known resource. The backend selector is locked during pending Start/Preview/Error Queue requests and active runs.

The `Supported devices` panel has a separate backend filter. It initially follows the current communication backend; changing the filter changes only the Model/Connections list, not the run settings.

#### Choose an expected model

| Choice | Behavior at Start |
| --- | --- |
| `Auto-detect` | Resolve the connected instrument using a fresh IDN preflight |
| `Require 34460A` or `Require 34461A` | Fail unless the fresh IDN matches the selected supported model |

When a scan recognizes a supported IDN, WebUI may reload model-specific display options while leaving Expected model on Auto-detect. Requiring 34460A hides 10 A ranges, current terminal selection and external trigger modes; its Custom reading memory is 1000 readings.

**Important:** Expected model is an IDN guard and display context, not a capability override. A scan result or disabled UI control does not replace Core safety checks or unlock support. See [Supported Models](../core/supported-models.md) for exact support scope.

### Run and Output Settings

| Setting | Description |
| --- | --- |
| `Timeout ms` | VISA I/O timeout for instrument commands and reads. Blank uses the default `5000`; accepted range is `100` to `600000`. This is not the trigger wait (`Trigger timeout ms`) and not the Frequency measurement `Timeout` in Measurement options. |
| `Trigger timeout ms` | How long trigger workflows wait before the protective timeout/re-arm path. Blank uses the default `10000`. Shown for trigger modes that wait. |
| `Max samples` | Non-custom trigger modes only: blank runs until Stop, or enter a count to end after that many readings. Keep new setups bounded while checking wiring, measurement type, and trigger behavior. Custom modes use Trigger count x Sample count instead. |
| `CSV output`, `CSV path` | Checked by default; see [CSV Output](#csv-output) for format, time columns, path selection, and opening the file. |

### Measurement Settings

Choose a `Measurement` option that matches the instrument wiring:

| Type | UI options |
| --- | --- |
| Voltage | `DC voltage`, `AC voltage`, `DC voltage ratio` |
| Current | `DC current`, `AC current` |
| Frequency / period | `Frequency`, `Period` |
| Resistance | `2-wire resistance`, `4-wire resistance` |

| Setting | Description |
| --- | --- |
| `Measurement` | Selects what the instrument measures: DC or AC voltage, DC or AC current, DC voltage ratio, Frequency, Period, or 2-wire or 4-wire resistance. Match this to the instrument wiring before starting a run. |
| `Auto range` | Lets the instrument choose the measurement range. Keep it enabled for first runs unless the measurement procedure requires a fixed range. |
| Manual range | Manual range fields are used when Auto range is disabled. Choose a range that safely covers the expected signal. |
| `NPLC` | Controls integration time for DC and resistance measurements. Higher values are slower and can be more stable. AC, Frequency, and Period modes use their AC filter setting instead. |
| `Auto zero` | Offset handling where supported: `On`, `Off`, or `Once` (see note below). |
| `AC filter` | AC voltage, AC current, Frequency, and Period (see note below). |
| `Gate time` | Applies only to Frequency and Period. The default is `0.1 s`; available choices are `0.01`, `0.1`, and `1 s`. |
| `Timeout` | In the Measurement options applies only to Frequency. Keep `Auto` unless the procedure requires `1 s`. Period hides this control and does not send a timeout command. |
| Frequency and Period units | Frequency values are shown and stored in `Hz`. Period values are shown and stored in `s`; the WebUI does not automatically rescale these units. |
| `Current terminal` | Applies to current measurements. Confirm the physical lead is connected to the matching current terminal before starting the run. |
| `DCV input Z` | DC voltage and DC voltage ratio only (see note below). |
| DC voltage ratio | Specialized measurement; use only when the test setup explicitly requires ratio measurement. On 34460A it is open only on USB / System VISA. |
| `VM Comp slope` | Rear-panel VM Comp output pulse slope (see note below). |

Notes:

- `Auto zero`: `On`/`Off`/`Once` are offered for DC current, DC voltage, and
  2-wire resistance. `Once` performs a single zero (offset) measurement instead
  of re-zeroing for every reading. DC voltage ratio offers only `On`; AC,
  Frequency, Period, and 4-wire resistance do not offer Auto zero. It can
  improve accuracy but may slow readings; leave it at the normal setup value
  unless the measurement procedure calls for a change.
- `AC filter`: for AC voltage and AC current, `Keep current setting` leaves the
  instrument's current filter unchanged. Frequency and Period select `20 Hz`
  by default; the summary may show this as `>20 Hz`.
- `DCV input Z`: `Default` leaves the current instrument setting unchanged,
  `10M` selects 10 MOhm, and `Auto` enables the instrument
  automatic/high-impedance behavior. Keep `Default` unless the measurement
  procedure requires another input impedance.
- `VM Comp slope`: `Leave unchanged` preserves the current setting; choose
  `Pos` or `Neg` only when the test setup explicitly uses the VM Comp output.

### Trigger Settings

| Setting | Description |
| --- | --- |
| `Trigger mode` | Controls when samples are taken. The Choosing A Trigger Mode section above explains the simple and Custom workflows and the fields that appear for each mode. |
| `HW delay s` | In `Real` mode, `HW delay s` waits after an external trigger before measurement. Leave it unchanged unless the external setup requires a delay. |
| `Trigger timeout ms` | Controls how long trigger workflows wait before the protective timeout path is used. Increase it only when the measurement setup intentionally waits longer. |
| `HW slope` | In `Real` mode, `HW slope` selects the physical trigger edge. Match it to the signal source connected to the instrument. |

## Live Data Chart Scale

The `Live data` panel's `Trend` section provides `Scale mode` controls. These change the chart display only. They do not change instrument settings, SCPI commands, CSV output, or recorded values. Y-axis labels appear at the left of each grid line.

| Scale mode | Display basis | Best for |
| --- | --- | --- |
| `Auto deviation` (default) | Difference from the first numeric sample | Drift and stability |
| `Auto absolute` | Actual minimum/maximum of visible recent samples | Measured range |
| `Manual span` | First sample plus/minus the entered span | Fixed display scale |
| `Range step` | First sample plus/minus the selected manual Range | Range-based display scale |

### Worked examples

| Mode | Example input | Display |
| --- | --- | --- |
| Auto deviation | First `5.0000 V`; later `5.0002 V`, `4.9998 V` | `+0.0002 V`, `-0.0002 V` |
| Auto absolute | Visible samples `4.9998 V` to `5.0004 V` | Based on the actual range |
| Manual span | First `5.000 V`; span `0.010 V` | `4.990 V` to `5.010 V` |
| Range step | First `5.000 V`; manual Range `0.010 V` | `4.990 V` to `5.010 V` |

### Display limits

- Auto deviation is not an absolute Y-axis chart.
- Auto absolute can rescale when an outlier appears, making small changes look flatter.
- Manual span uses a fixed positive span in the raw unit (`V`, `A`, `Ohm`, `Hz`, `s`); for voltage, `0.01` means `0.01 V`, not `0.01 mV`.
- Range step is available only when Auto range is off and a manual Range is selected. It does not display the instrument's auto-selected hardware range, which WebUI does not know.

**Note:** Manual span clamps values outside its baseline-plus/minus-span boundaries; Range step may clamp values outside its corresponding boundaries. Manual span does not have a separate clipped indicator. Check the recorded values rather than inferring a measurement limit from the chart.

## CSV Output

The `Output Settings` panel follows `Run Setup` and is expanded by default.

### Choose a format and time columns

| `CSV format` | Output |
| --- | --- |
| `Data` (default) | `timestamp_utc_plus_8,value,unit` |
| `Full` | Previous ten-column layout: `timestamp_utc_plus_8,measurement_type,value,unit,trigger_id,trigger_source,trigger_metadata,measurement_metadata,resource_id,status` — choose it when you need trigger/measurement metadata, the resource, or per-reading status |

The two independent `Time columns` options are off by default:

| Option | CSV field | First row |
| --- | --- | --- |
| `Elapsed time (s)` | `elapsed_s` | `0.000` |
| `Sample interval Δt (s)` | `delta_t_s` | Blank |

Both columns use the PC writer's monotonic clock in seconds with three decimal places. Buffered readings from one batch share a PC receipt time, not an instrument ADC sample interval.

### Set a path and open the file

1. Check that `CSV output` is enabled (default).
2. Click `Select` to open the folder picker on the Windows computer running WebUI.
3. Confirm the generated timestamped `CSV path`, or edit it manually before clicking `Start`.
4. After the run stops and has a CSV path, click `Open CSV` to open the last completed run's CSV with the Windows default application.

Clearing CSV output disables the path, Select, format and time-column controls without clearing their values; re-enabling it restores them. Disabling CSV does not affect Live data, captured samples, status, Stop or cleanup. Open CSV is disabled during a run or after a no-CSV run.

## Stop and Exit

### Desktop Application

Use `Stop` when intentionally ending the current acquisition run. When finished
with Desktop, close the Desktop application window normally. Desktop requests
graceful shutdown and cleanup before exiting. If Desktop reports that cleanup is
not complete, wait for cleanup to finish and then close the window again.

### Browser WebUI

Use `Stop` to stop the active acquisition run. The WebUI keeps the latest
readings visible after the run stops so you can review them. Then use `Quit` in
the small running launcher window to stop the local WebUI server and close the
launcher. Closing only the browser tab does not stop the server. If `Quit`
reports `Shutdown incomplete`, cleanup has not finished and the launcher stays
open: wait for cleanup to finish, then click `Quit` again.

## Common Problems

### The Browser WebUI does not open

Open the running URL shown in the launcher window. The default starting address
is:

```text
http://127.0.0.1:8767/
```

If the page still does not load, return to the launcher and check whether it
shows a startup error.

### The launcher says the port is already in use

Check whether the full port window appeared (automatic candidates exhausted) or
the launcher window closed after `Start failed` (fixed-port conflict or another
bind error). The port rules are in [Browser WebUI](#browser-webui) above: enter
another legal port in the fallback window, or relaunch with a different fixed
port.

### Scan Device finds nothing

Check that:

- The instrument is powered on.
- The supported USB or LAN connection is attached.
- The VISA driver can see the instrument.
- No other program is holding the instrument connection.

You can still type a known VISA resource manually.

### Scan Device cannot infer the model

If the scan shows that no registered model matched this instrument, Core will
reject unsupported live runs. First confirm the instrument is a supported model
on a supported connection and backend (see
[Supported Models](../core/supported-models.md)). `Start` still performs a
fresh IDN preflight, which helps only if the IDN was temporarily unreadable
during the scan; if the IDN still cannot be identified at Start, the run is
rejected. Selecting `Require 34460A` or `Require 34461A` does not unlock an
unidentified or unsupported instrument.

### Start says the selected model does not match the IDN

Select the model named in the message from `Device options`, or return
`Expected model` to Auto-detect. This means the connected instrument IDN clearly
matched a supported model different from the required WebUI model.

### Start is blocked

If `Start` or `Preview plan` is blocked or disabled, check the selected
`Execution mode`:

- `Real`: Make sure `VISA resource` is filled in.
- `Simulate`: Make sure a `Simulation model` is selected. No VISA resource is required.
- `Dry-run`: Make sure a `Planning model` is selected and use `Preview plan`. No VISA resource is required.

Also hover over the disabled `Start` button: when the current connection,
backend, measurement, or trigger combination is outside the supported range,
the button tooltip names the reason and the Status log may show nothing. Check
`Supported devices` and the `VISA Backend` selection against
[Supported Models](../core/supported-models.md). For other blocked settings,
the Status log shows the highlighted setting that needs attention.

### Open CSV is disabled

`Open CSV` is disabled until a CSV-enabled run stops and a completed CSV path is
available. It also stays disabled while a run is active or when `CSV output`
was cleared.

### A hardware trigger run appears to wait

In `Real` mode, External trigger modes wait for the physical trigger
signal. If the trigger signal is missing, the run can wait or re-arm according to the configured
timeout behavior.

## Operator Safety Notes

Before and during a run, check:

- [ ] No other CLI, WebUI, logger, test process, or VISA application controls
  the same instrument.
- [ ] Input wiring and current terminal match the selected measurement.
- [ ] New setups start in Immediate mode with `Auto range` enabled, unless a
  fixed range is required.
- [ ] In `Real` mode, external trigger wiring and polarity are part of the
  measurement setup.
- [ ] The run is stopped before disconnecting the instrument, when practical.
