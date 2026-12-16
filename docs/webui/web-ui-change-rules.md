# Web UI Change Rules

This document is the maintainer and agent-facing working contract for Web UI
polish and reorganization work. It is not an operator guide. It exists to let
UI work move quickly without damaging the measurement, trigger, VISA, or
cleanup behavior underneath.

Read this file before changing code. Also read `AGENTS.md` and the current
task context.

## Goal

Improve the browser UI only:

- Make the existing Web UI clearer, denser, more polished, or easier to use.
- Preserve the current instrument behavior and API contracts.
- Leave backend, SCPI, trigger, acquisition, storage, and cleanup behavior
  untouched unless the user explicitly asks for a backend change and confirms
  the risk.

Assume a supported digital multimeter is connected as real hardware. A UI
mistake can start the wrong measurement, arm the wrong trigger mode, or leave
the instrument in a bad state, so treat all non-visual changes as high risk.

## Files You May Change For UI Polish

Preferred editable files:

- `src/meters_tool_webui/static/index.html`
- `src/meters_tool_webui/static/styles.css`
- `src/meters_tool_webui/static/*.js`

Optional, only when a stable UI contract changes or a new public behavior needs
contract coverage:

- `tests/webui/test_webui_api.py`
- `tests/webui/test_webui_static.py`

Optional documentation updates:

- `docs/webui/web-ui-change-rules.md`, only when the UI contract itself
  changes or this document becomes stale.
- When UI labels or behavior change, update `docs/webui/README.md` and
  `README.zh-TW.md`, `docs/webui/USER_GUIDE.md` and `USER_GUIDE.zh-TW.md`
  (both languages together), and `docs/webui/localization-contract.md` when
  keys or surfaces change. Regenerate bundled offline Help from its source
  documents per `docs/help/README.md`; never hand-edit generated Help HTML.

Keep edits surgical. Do not touch unrelated files.

## Files And Behavior You Must Not Change

Do not change these files for a visual UI task:

- `src/meters_tool_core/acquisition.py`
- `src/meters_tool_cli/cli.py`
- `src/meters_tool_core/instrument.py`
- `src/meters_tool_core/measurement.py`
- `src/meters_tool_core/models.py`
- `src/meters_tool_core/storage.py`
- `src/meters_tool_core/command.py`
- Backend behavior in `src/meters_tool_webui/web_ui.py`

Do not change any SCPI, VISA, measurement, trigger, timeout, or cleanup
behavior. Specifically do not change:

- SCPI commands or command ordering.
- VISA timeout behavior.
- Trigger wait strategy.
- `TRIG:DEL`, `NPLC`, Auto Zero, Auto range, VM Comp, DCV Input Z behavior.
- Stop/release/local behavior.
- Hardware trigger timeout handling.
- Whether hardware-triggered reads use `FETC?`.
- Whether software-triggered reads use `READ?`.
- Cleanup order.
- The one-active-run-per-backend-process design.

If a UI idea seems to require any of the above, stop and write the requested
backend/API change as a proposal instead of implementing it.

## Current Web UI Shape

Developer runtime entry point:

```powershell
.\.venv\Scripts\meters-tool-webui.exe --port 8767
```

Operator releases may start from Electron Desktop or Browser WebUI, as
documented in `USER_GUIDE.md`. Both reuse the same WebUI application and
operator workflow. The Browser WebUI launcher begins its bounded automatic port
search at `8767`; the actual local port may be higher when another process
already owns a candidate.

Default starting URL:

```text
http://127.0.0.1:8767/
```

The Web UI is intentionally simple:

- Backend: FastAPI/Uvicorn in `src/meters_tool_webui/web_ui.py`.
- Frontend: static HTML/CSS/JavaScript in `src/meters_tool_webui/static/`.
- No Node build step.
- No frontend package manager.
- No external CDN dependency.
- No framework migration unless explicitly approved by the user.

## Localization Boundary

Read the [WebUI Localization Contract](localization-contract.md) before any
localization change. Preserve element IDs, form names, canonical values, API
fields, and runtime schemas. Raw machine values drive comparison,
de-duplication, suppression, validation, and control logic; translations are
display-only, with English as the mandatory fallback.

Use one HTML page for all locales. Do not add a duplicate page per locale, an
external translation service, a CDN dependency, a frontend framework or build
system, or backend locale coupling. Browser locale state must not alter Core or
API behavior.

Support-summary semantic keys are additive presentation metadata. Preserve the
existing English `status_text`, `runtime_driver_note`, `open_workflows`,
`limits`, and `pending` fields as backward-compatible fallbacks. Semantic keys
must never authorize a workflow or affect support policy. Raw
`validation_status`, transport, backend, model, and profile identity remain
machine values. Do not add a backend locale input or return locale-dependent
support behavior.

Keep the permanent top-right globe-and-text button limited to `en` and `zh-TW`,
with saved locale precedence, browser detection, English fallback, and the
`meters-tool.webui.locale` key. Runtime switching must update presentation from
cached browser state without a reload, API request, polling/SSE restart, form
reset, or active-run reset. Preserve raw diagnostic text and all canonical
form/runtime values. Keep catalog terminology and browser presentation aligned
with the localization contract while retaining those boundaries.

## API Contract To Preserve

Do not rename, remove, or repurpose these endpoints:

- `GET /`
- `GET /api/capabilities`
- `GET /api/resources?verify=true&live_only=true`
- `POST /api/runs`
- `POST /api/plan`
- `GET /api/runs/current`
- `GET /api/runs/current/events`
- `POST /api/runs/current/command`
- `POST /api/runs/current/stop`
- `POST /api/runs/current/open-csv`
- `POST /api/csv/select-folder`
- `POST /api/diagnostics/error-queue`
- `GET /help/` and the `/help` static mount (bundled offline Help)
- `/static` static mount (bundled frontend assets)

Do not change request payload names in `app.js` unless the backend and tests
are intentionally changed by a separate approved backend task.

`GET /api/runs/current` also carries WebUI-owned Live data display fields:

- `latest_sample`
- `recent_samples`
- `sample_capacity`

Do not remove or rename those fields without updating the Live data panel,
tests, and relevant WebUI docs. They are derived from Core `sample` events and
must not trigger extra VISA reads.

Important payload fields currently sent by the UI include:

- `resource`
- `instrument_model`
- `visa_library`
- `simulate` for simulated runtime requests
- `csv_enabled`
- `csv`
- `csv_format`
- `csv_time_columns`
- `timeout_ms`
- `trigger_timeout_ms`
- `trigger_count_infinite`
- `monitor_overflow`
- `stop_on_overflow`
- `trigger_mode`
- `measurement`
- `nplc`
- `auto_zero`
- `auto_range`
- `measurement_range`
- `dcv_input_impedance`
- `vm_comp_slope`
- `ac_bandwidth_hz`
- `gate_time_s`
- `freq_period_timeout`
- `current_terminal`
- `max_samples`
- `timer_interval_s`
- `trigger_count`
- `sample_count`
- `buffer_drain_size`
- `allow_buffer_overflow_risk`
- `hw_trigger_slope`
- `hw_trigger_delay_s`
- `sw_min_interval_ms`
- `sw_queue_max`

The Web Trigger button sends `{ "metadata": { ... } }` to
`POST /api/runs/current/command`. Empty trigger metadata sends
`{ "metadata": { "source": "web-ui" } }`; non-empty metadata must remain a
JSON object and is merged into that default metadata object.

The command endpoint uses a WebUI-private request payload containing only
`metadata`; it must not reuse the Worker command envelope or response builder.
After `202`, the frontend fetches current run status separately.

The UI must continue to use `/api/capabilities` as the source of truth for
measurement options, range options, NPLC options, defaults, and trigger modes.
Do not invent measurement or trigger options in the frontend.

Execution mode is page-local and defaults to `Real` on every load. Real uses
`POST /api/runs` unchanged. Simulate also uses `POST /api/runs`, requires an
explicit supported model, and sends a deterministic no-hardware simulator
resource. Dry-run uses `POST /api/plan`, requires an explicit supported model,
and must not create an active run or repopulate Live data. Disable execution
mode controls while a Start, Preview, or Error Queue request is pending or a
run is active;
keep the event guard simple.

## DOM And Form Contract To Preserve

You may reorganize layout and visual grouping, but preserve functional IDs,
`name` attributes, and scope attributes unless the stable UI contract changes.
Only update source-string/static tests for those stable contracts; do not lock
CSS colors, layout measurements, helper function names, local JavaScript
variable names, or panel copy as a substitute for behavioral coverage. See the
root [Testing Guidelines](../testing-guidelines.md).

Important IDs, grouped by area (the full set in `index.html`; do not rename
them without updating `dom.js`, tests, and docs together):

- Toolbar: `theme-toggle`, `theme-toggle-label`, `locale-toggle`,
  `locale-toggle-label`, `help-button`
- Device / Resource: `device-resource-section`, `device-resource-summary`,
  `supported-devices-toggle`, `supported-devices-panel`,
  `supported-devices-title`, `supported-devices-body`,
  `device-options-toggle`, `device-options-panel`, `device-options-title`,
  `visa-library`, `execution-model-label`, `instrument-model`,
  `execution-model-help`, `model-support-summary`, `model-support-status`,
  `model-support-open`, `model-support-limits`, `model-support-pending`,
  `error-queue-heading`, `error-queue-max-reads`, `read-error-queue`,
  `toggle-device-resource`, `device-resource-body`, `resource`,
  `resource-select`, `refresh-resources`
- Run / Output / Measurement / Trigger: `run-form`, `measurement`,
  `trigger-mode`, `csv-enabled-checkbox`, `select-csv-folder`,
  `csv-path-input`, `csv-format`, `csv-elapsed`, `csv-delta`,
  `range-container`, `range-unit`, `measurement-range`, `range-suffix`,
  `auto-zero-container`, `nplc-field`, `nplc`, `ac-bandwidth-container`,
  `ac-bandwidth`, `gate-time-container`, `gate-time`,
  `freq-period-timeout-container`, `freq-period-timeout`,
  `current-terminal-container`, `current-terminal`, `trigger-options-panel`,
  `timer-trigger-checkbox`, `sw-min-interval-container`,
  `sw-queue-max-container`, `timer-interval-container`,
  `trigger-metadata-container`, `trigger-metadata`
- Live data / Status / actions: `live-data-heading`, `live-data-summary`,
  `status-state`, `status-captured`, `status-errors`, `status-overflow`,
  `status-integrity`, `status-csv`, `start-run`, `trigger-run`, `stop-run`,
  `open-csv`, `webui-state-indicator`, `command-state-indicator`,
  `live-state-indicator`, `live-latest-value`, `live-latest-time`,
  `live-latest-trigger`, `toggle-live-chart`, `live-chart-content`,
  `live-chart-scale-mode`, `live-chart-scale-mode-help`,
  `live-chart-manual-span-field`, `live-chart-manual-span`,
  `live-chart-scale-info`, `live-chart-shell`, `live-trend-chart`,
  `live-chart-empty`, `toggle-live-stats`, `live-stats-grid`, `live-stat-min`,
  `live-stat-average`, `live-stat-max`, `live-stat-span`, `live-stat-std-dev`,
  `live-stat-sample`, `toggle-live-samples`, `live-table-wrap`,
  `live-samples-body`, `live-sample-metadata`, `live-selected-sample`,
  `close-live-sample-details`, `live-sample-details`, `toggle-status-details`,
  `latest-status`, `error-queue-summary`, `status-details`, `fatal-error`,
  `cleanup-status`, `dry-run-plan-result`, `dry-run-plan`,
  `error-queue-result`, `error-queue-details`, `raw-status`

Important UI scoping attributes:

- `data-mode-scope="simple"`
- `data-mode-scope="software"`
- `data-mode-scope="custom"`
- `data-mode-scope="hardware"`
- `data-mode-scope="software-trigger"`
- `data-mode-scope="trigger-timeout"`
- `data-measurement-scope="voltage-dc,voltage-dc-ratio"`

Keep `.is-hidden` behavior available. Hidden controls must be disabled so stale
values are not submitted from inactive modes.

## Behavior That Must Stay True

The UI may look different, but these behaviors must remain true:

### Device, model, and backend

- In `Real` mode, Start refuses to run until a VISA resource is entered or
  selected. Simulate and Dry-run instead require an explicit supported model
  and no VISA resource.
- Scan Device calls `/api/resources?verify=true&live_only=true`.
- Selecting a live resource copies it into the VISA resource input.
- Measurement options are populated from `/api/capabilities`.
- The Expected model selector reloads `/api/capabilities?model=<model>` only
  for explicit 34460A/34461A choices; Auto sends no `instrument_model` and
  relies on backend Start IDN preflight.
- The selector's canonical values stay unchanged; its display wording is
  localized (`Expected model` / `Auto-detect` / `Require 34460A` in English,
  `預期型號` / `自動偵測` / `要求 34460A` in Traditional Chinese).
- Scanned live resource metadata may reload capabilities while Auto is
  selected, but it must not overwrite an explicitly selected expected model.
- `/api/capabilities?model=34460A` must surface the limited 34460A profile:
  no external trigger modes, no current terminal choices, no 10 A current
  range, and a 1000-reading memory limit.
- Direct `POST /api/runs` must still be rejected through Core validation for
  unsupported 34460A combinations, even when frontend controls are bypassed.
- The selected Expected model must remain an expected-model guard and display
  context only. Do not treat it as a live feature unlock or let it override the
  detected `*IDN?` profile.
- Disabled or hidden frontend controls are UX only. Core support policy and
  the `run_start_session()` runner final gate must remain the safety boundary
  for browser, WebUI backend, and direct API submissions.
- Device options exposes System VISA (default) and PyVISA-py (`@py`) only.
  Pass `visa_library` through scan, verify, Start, and Preview. Backend changes
  invalidate old scan/capability responses and resources; lock selection while
  Start/Preview/Error Queue is pending or a run is active. The Supported devices panel uses
  an independent viewing filter backed by Core Product-open metadata.
- Do not infer LAN/TCPIP or pyvisa-py `@py` support from USB/system-VISA
  support. Exact model/transport/backend support remains defined by Core and
  the canonical support matrix in `docs/core/supported-models.md`.
### Measurement

- Range choices are populated from the selected measurement definition.
- NPLC choices are populated from the selected measurement definition.
- NPLC is hidden/disabled when unsupported.
- DCV Input Z appears only for `voltage-dc` and `voltage-dc-ratio`.
- AC, Frequency, and Period measurements do not show NPLC.
- AC measurements show AC filter where supported.
- Frequency and Period show AC Filter and Gate Time from `/api/capabilities`.
  Frequency also shows Timeout. Period and other measurements hide and disable
  Timeout.
- Current measurements show current terminal where supported.
### Trigger

- Non-custom trigger modes show `max_samples`.
- `software` mode shows `timer_interval_s` only when Timer trigger is checked.
- Custom trigger modes show trigger count, infinite trigger count, sample
  count, buffer drain size, monitor overflow, stop on overflow, and buffer
  overflow risk.
- External trigger modes show hardware slope, hardware delay, and trigger
  timeout.
- Software-triggered manual modes show software minimum interval, software queue
  max, and trigger metadata. These controls are hidden/disabled while the
  software timer is enabled.
- The Trigger button appears only for manual software-triggered modes:
  `software` without Timer trigger, and `software-custom`.
- Stop calls `POST /api/runs/current/stop`.

### CSV

- The default-checked CSV output control sends `csv_enabled`. Clearing it
  disables the CSV path, Select, format and time controls without clearing their
  current values. The expanded Output Settings panel follows Run Setup, shares
  `run-form`, defaults to `data`, and offers independent elapsed/delta columns.
- Open CSV calls `POST /api/runs/current/open-csv` and must use the backend's
  current or latest completed CSV path, not a frontend-supplied path.
- Select CSV folder calls `POST /api/csv/select-folder` and fills the existing
  CSV input with the returned timestamped path when a folder is selected.
### Live data and Status

- Live data and status updates are driven by Server-Sent Events (SSE) via
  `GET /api/runs/current/events` as the primary mechanism, falling back to
  polling `GET /api/runs/current` every 1s if the SSE connection is lost or
  unavailable.
- The Status panel keeps a five-line terminal-style log. It starts blank, adds
  frontend operation messages and changed backend `latest_status` values, and
  does not spam identical poll results or multiple SSE fallback messages.
- Fatal error, cleanup status, and raw status remain available in the
  `Show Details` / `Hide Details` collapsible area.
- Live data renders from the SSE stream snapshots (which share the same JSON shape as `GET /api/runs/current`). It shows the
  latest sample, a browser-side trend chart, the latest 5000 samples, and
  selected-sample trigger/measurement metadata. It must not query the
  instrument or read the CSV to update the live view.
- A stopped run keeps its Live data sample window until the next Start creates
  a fresh run.
### Labels and omitted controls

- Blankable input and textarea labels may show `(Optional)`. Do not mark fields
  optional if they are required in the current mode, such as VISA resource,
  Range when Auto range is off, custom trigger count/sample count, or Timer
  interval when Timer trigger is checked.
- Group a field title and its optional marker in the existing `.label-title`
  wrapper so they remain inline at ordinary widths and wrap naturally only
  when space is genuinely narrow.
- CLI compatibility-only controls remain omitted from the UI:
  `current_range`, `enable_hw_trigger`, and `sw_trigger_port`.

## Visual Design Boundaries

Allowed:

- Improve layout, grouping, spacing, colors, typography, responsive behavior,
  focus states, disabled states, and status readability.
- Reword visible labels when the meaning stays identical.
- Add static helper text only when it reduces operational ambiguity.
- Add purely client-side affordances such as tabs, collapsible panels, badges,
  warnings, or summaries.
- Add small CSS-only motion if it does not distract from measurement safety.

Avoid:

- Marketing-style landing pages. The first screen should remain the usable
  control console.
- Decorative changes that make controls harder to scan.
- Hidden controls that still submit stale values.
- Extra network dependencies.
- A frontend build chain.
- Broad rewrites of `app.js` when a small change is enough.

For this project, clarity beats spectacle. The UI should feel like an
instrument control console: readable, calm, direct, and hard to misuse.

## When To Ask Before Continuing

Ask the user before implementing if the request requires:

- New backend endpoints.
- New payload fields.
- New measurement modes.
- New trigger modes.
- Any change to SCPI, VISA, trigger timing, timeout, cleanup, or stop behavior.
- A new dependency, frontend framework, build tool, icon package, charting
  library, or CDN.
- Removing an existing control.
- Changing what Start, Trigger, Stop, or Scan Device does.

If unsure whether a change is visual or behavioral, treat it as behavioral and
ask.

## Required Checks Before Completion

Run the narrowest relevant checks first:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/webui/test_webui_api.py tests/webui/test_webui_static.py -q -p no:cacheprovider
```

Add the focused test files for the surface you touched, for example
`test_webui_i18n.py`, `test_webui_locale_switching.py`,
`test_webui_presentation_i18n.py`, `test_webui_run_form_i18n.py` (language),
`test_webui_theme.py` (theme), `test_webui_help.py` (Help),
`test_webui_error_queue_api.py` (Error Queue), and
`test_webui_live_chart_math.py` (chart scale).

If any JavaScript module changed, also run:

```powershell
Get-ChildItem src\meters_tool_webui\static\*.js |
  ForEach-Object { node --check $_.FullName }
```

When practical, run broader smoke tests:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/webui/test_webui_api.py tests/webui/test_webui_static.py tests/core/test_capabilities.py tests/core/test_measurement.py -q -p no:cacheprovider
```

If the local environment lacks dependencies, say exactly what could not run and
why. Do not claim validation that did not happen.

## Manual UI Smoke Checklist

If you can run the app locally, verify:

- The page loads at `http://127.0.0.1:8767/`.
- No browser console errors appear on first load.
- Scan Device updates the live resource selector or shows no live resources.
- Changing measurement updates range unit, range options, and NPLC visibility.
- `voltage-dc` shows DCV Input Z; other measurements hide it.
- Frequency shows AC Filter, Gate Time, and Timeout with defaults `20 Hz`,
  `0.1 s`, and `Auto`. Period shows the same filter and gate time defaults but
  hides Timeout.
- Trigger mode changes show and hide only the relevant fields.
- Trigger button visibility matches manual software-triggered modes.
- Status log appends messages without layout breakage, and Show Details toggles
  the raw detail area open and closed.
- Live data latest value, chart, table, and sample details update after a
  simulated or real sample is captured.
- Optional markers appear only on blankable inputs/textarea fields.
- Language toggle switches English / Traditional Chinese immediately without
  reload, API requests, or form/run reset; theme cycles System/Light/Dark.
- `Help` opens the bundled guide in the current language (new tab in Browser
  WebUI, system browser in Desktop).
- Backend selection (System VISA / PyVISA-py), Supported devices filter, and
  resource support labels update without changing the run form unexpectedly.
- `Read Error Queue` works in Real (with a resource), Simulate, and Dry-run,
  and locks execution-mode/backend/Scan controls while pending.
- CSV format (`Data`/`Full`) and elapsed/delta time columns send the expected
  payload; execution modes Real/Simulate/Dry-run behave as documented.
- Live chart scale modes (Auto deviation, Auto absolute, Manual span, Range
  step) render, with Range step gated on Auto range off plus a manual Range.
- Mobile width around 390 px does not overlap text or controls.
- Desktop width around 1280 px remains scannable.

Do not perform real-instrument high-risk trigger experiments unless the user
explicitly asks. If an instrument is connected and the user requests a smoke
test, start with low-risk immediate mode, Auto range on, `max_samples=1`.

## Completion Summary

When finished, provide this short summary:

- Files changed.
- What visual/user workflow problem was addressed.
- Any behavior intentionally preserved.
- Tests and checks run, with pass/fail results.
- Manual UI checks run, with viewport notes if relevant.
- Any skipped validation and why.
- Any risk or follow-up that requires backend approval.
