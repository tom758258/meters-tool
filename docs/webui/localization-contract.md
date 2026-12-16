# WebUI Localization Contract

## Purpose And Boundary

This contract governs localization of the browser WebUI. The first maintained
locales are `en` and `zh-TW`. English is the complete source locale and the
mandatory fallback locale.

The WebUI uses a dependency-free localization runtime with English as the
complete source and fallback locale and Traditional Chinese as the second
supported locale. The runtime covers static and dynamic browser presentation,
safe interpolation, support-summary semantic keys, locale selection and
persistence, and state-preserving runtime switching.

The Windows launcher GUI is outside this browser-localization scope unless a
separate change is approved. CLI output, Core messages, CSV, JSON, and JSONL
are outside this browser-localization contract.

### Runtime And Current Behavior

The static root provides 16 native ES modules. The localization-relevant ones
are:

- `locale_en.js` exports the frozen English source catalog `EN_MESSAGES`;
- `locale_zh_tw.js` exports the frozen Traditional Chinese catalog
  `ZH_TW_MESSAGES`;
- `i18n.js` exports the locale contract and translator API;
- `locale_ui.js` owns initial-locale resolution, storage, and the language
  button;
- `dom_i18n.js` applies static `data-i18n*` bindings;
- `presentation_i18n.js` maps known dynamic presentation values to keys;
- `theme_ui.js` owns the Appearance control beside the language control.

The remaining modules (`api.js`, `app.js`, `dom.js`, `live_chart_math.js`,
`live_data.js`, `run_form.js`, `run_form_payload.js`, `run_form_support.js`,
`status.js`) render through the same catalogs where they present text.

The production catalogs contain the static HTML, dynamic run-form,
app/resource, status/log, Live data, dynamic ARIA, and recognized browser-error
presentation. English fallback literals remain in `index.html`, and the browser
applies the static bindings once before the existing UI initialization. Dynamic
translated nodes render through the same singleton and retain semantic binding
metadata where practical. Status comparisons, suppression, de-duplication,
software-trigger burst handling, and control decisions continue to use raw
machine values.
Unknown Core/backend/status diagnostics remain raw fallbacks, and raw status
JSON, sample metadata, and schemas are not translated. Browser HTTP errors keep
FastAPI `detail` as first priority, then preserve structured command-response
`message` and raw `reason` values before the HTTP status-text fallback. Exact
known command messages may therefore use semantic browser translations, while
unknown rejection reasons remain raw diagnostics. The singleton module starts
in English, then `app.js` explicitly resolves the initial browser locale before
the first translated render.

Support-summary presentation adds `status_key`, `runtime_driver_note_key`,
`open_workflow_keys`, `limit_keys`, and `pending_keys` as additive
support-summary presentation metadata. The existing English prose fields
remain unchanged API fallbacks. The browser prefers recognized semantic keys,
but the prose lists remain the authoritative inventory: missing, malformed,
unknown, short, or long key lists safely fall back positionally to prose and
cannot add entries. Raw validation status, transport, backend, model, and
profile values remain machine values. The latest raw support summary is cached
so its presentation can be recomputed without another capability request.

`locale_ui.js` provides explicit initial-locale resolution, safe storage
access, `<html lang>` synchronization, language-button rendering,
and one-time click wiring. `app.js` resolves and applies the locale before its
first `applyStaticTranslations(document)` call. Manual switching re-renders
static bindings and cached run-form, resource, support-summary, status/log, and
Live data presentation without reload or runtime/API requests. API endpoints,
Core, support policy, SCPI, VISA, trigger, acquisition, CSV, JSON, JSONL, SSE,
and cleanup contracts are unchanged. The catalogs and the static/dynamic bindings
are the authoritative record of current keys; the inventory below records
ownership and classification by surface and must be updated with them, not
treated as a standalone key list.

The English / Traditional Chinese catalogs use the following quality and
terminology rules. The Traditional Chinese Auto range control
label is `自動量程（Auto range）`, while ordinary prose and compact summaries
remain `自動量程`. Dynamic optional field labels use the shared inline
`.label-title` structure. These presentation refinements do not change form,
API, support-policy, runtime, or machine contracts.

The runtime exports these constants:

```text
SOURCE_LOCALE = "en"
FALLBACK_LOCALE = "en"
SUPPORTED_LOCALES = ["en", "zh-TW"] (frozen)
LOCALE_STORAGE_KEY = "meters-tool.webui.locale"
```

`LOCALE_STORAGE_KEY` defines the browser persistence contract. The pure i18n
module itself does not access storage; `locale_ui.js` owns safe storage access.
`isSupportedLocale(value)` accepts only the two exact maintained identifiers. It
does not map browser language results.

`createI18n({ catalogs, initialLocale, onMissingKey })` creates an isolated
translator with `getLocale()`, `setLocale(locale)`, and `t(key, params)`.
Catalog input must be a plain object containing plain-object catalogs for both
maintained locales. Keys must follow the flat semantic key convention, and
every message value must be a string. The factory validates and freezes
shallow copies without mutating caller-owned catalogs. A valid explicit
`initialLocale` is used; otherwise the initial locale is `en`. An invalid
explicit locale raises `RangeError`.

`setLocale(locale)` accepts only an exact maintained identifier, changes only
that translator's internal locale, and returns the resulting locale. A
rejected locale raises `RangeError` without changing the previous locale.
The production singleton is exposed through module-level `getLocale()`,
`setLocale(locale)`, and `t(key, params)` functions and starts in English.

`t(key, params)` requires a non-empty string key and looks up the current
catalog first, then the English source catalog. A key missing from both
catalogs is returned unchanged. The optional missing-key callback receives an
object containing `key`, `locale`, and `fallbackLocale`; diagnostics cannot
replace or hide the returned key.

Named interpolation replaces `{name}`-style placeholders only from matching
own properties in `params`, using ordinary string conversion. Repeated
placeholders are supported, extra parameters are ignored, and missing or
undefined parameters remain visible. Interpolation neither parses nor
executes markup. The runtime reads no DOM, browser locale, storage, or network
state and triggers no application action.

`dom_i18n.js` provides `applyStaticTranslations(root, translate)`. The
adapter recognizes only `data-i18n`, `data-i18n-placeholder`,
`data-i18n-title`, and `data-i18n-aria-label`, with optional JSON-object
parameters from `data-i18n-params`. It validates and translates all pending
bindings before writing through `textContent` or fixed safe attributes. Module
import has no DOM, storage, browser-locale, network, or application side effect.

## Locked Product Decisions

### Supported Locales And Initial Selection

The maintained locale identifiers are exactly:

- `en`
- `zh-TW`

The initial-locale precedence is:

1. A valid locale saved in `localStorage`.
2. Browser language detection.
3. English fallback.

The persistence key is `meters-tool.webui.locale`. A saved value outside the
maintained locale set is ignored. Detection considers only the first non-empty
entry of `navigator.languages` (falling back to `navigator.language`): a result
of `zh-TW`, `zh-TW-*`, `zh-Hant`, or `zh-Hant-*` selects `zh-TW`; every other
first result selects `en`, even if a later entry would match. Browser detection
is used only until the user makes a manual selection.

### Manual Language Control

The browser UI permanently provides one language button in the main
toolbar at the top right. It is independent from the Device options gear and
must not be hidden in Settings, a hamburger menu, or another dialog. While
there are only two maintained locales, it is a one-click toggle, not a
dropdown.

The button is a normal keyboard-operable `<button>` with a globe SVG and
visible text. The SVG is `aria-hidden`. The visible text names the current
locale: the English UI shows `English`, and the Traditional Chinese UI shows
`繁體中文`. Its accessible name describes the destination locale reached by
clicking, and the visible language name has its own `lang` attribute matching
the current locale.

The language and theme controls sit side by side at the top right of the main
toolbar, each presented as a labeled setting with the function name above its
control: `Appearance` and `Language` in English, with `外觀` and `語言` in
Traditional Chinese. These labels follow the same static translation contract
as other browser presentation text.

Switching language applies immediately without a page reload. It must not:

- stop an active run or issue a Start, Trigger, or Stop request;
- clear the VISA resource, CSV path, CSV output checkbox state, or any form value;
- change canonical measurement or trigger values;
- reset panel state, live samples, chart state, status, or other runtime UI state.

The switch updates `<html lang>` to `en` or `zh-TW` and saves the manual choice
under `meters-tool.webui.locale`. Storage read/write failures are ignored for
startup and persistence respectively, without surfacing a runtime error. A
third maintained locale may justify a language menu; while only two locales
are maintained, keep this control as a toggle.

## Ownership And Architecture Boundary

WebUI owns browser presentation only. Core owns request validation, profile
resolution, support policy, SCPI, VISA, acquisition, trigger routing, storage,
stop, and cleanup. Translation must never become authorization. Disabled
controls remain UX guidance only; Core remains authoritative for normal
browser submissions and forged or stale requests.

Translated values are display-only. Raw machine values remain the inputs to
runtime, validation, policy, comparison, suppression, and control decisions.

WebUI localization must not import CLI code. Core must not depend on
localization or browser locale state. The browser locale must not be sent to
Core to alter runtime behavior, validation, capability selection, or support
policy.

## Non-Translatable Machine Contracts

The following contracts must remain byte-for-byte canonical where the existing
contract requires it. Display text may be translated around a token, but the
token itself and submitted value remain unchanged.

In particular, localization must preserve API fields, canonical values, and
runtime schemas.

| Contract | Protected examples |
| --- | --- |
| Endpoint paths | `/api/capabilities`, `/api/resources`, `/api/runs`, `/api/plan`, `/api/diagnostics/error-queue`, `/api/runs/current`, `/api/runs/current/events`, `/api/runs/current/command`, `/api/runs/current/stop`, `/api/runs/current/open-csv`, `/api/csv/select-folder`, `/help/` and the `/help` mount, `/static` mount |
| HTTP contract | Methods, status behavior, media types, and validation envelopes |
| API fields | All request and response field names, including command envelope fields |
| SSE contract | Event name `run-status`, event IDs, data shape, and keepalive behavior |
| Measurement values | `voltage-dc`, `current-dc`, `frequency`, and every other canonical measurement value |
| Trigger values | `software`, `software-custom`, `external`, and every other canonical trigger mode |
| Model identity | `34460A`, `34461A`, `keysight-34460a`, `keysight-34461a` |
| Runtime values | Transport/backend values, support-policy statuses, run states, and command names such as `software_trigger` |
| DOM/form contracts | Form `name` attributes, contract element IDs, and `data-*` scope values |
| File/runtime schemas | CSV headers and metadata; JSON and JSONL keys; raw status JSON; trigger metadata keys |
| Error contracts | Core exception content and machine-readable error, reason, status, and command fields |

For example, a translated label may render `直流電壓（voltage-dc）`, but the
request must still submit:

```json
{"measurement": "voltage-dc"}
```

Units and technical tokens are not translated. Locale-aware display formatting
must never rewrite a canonical payload, raw sample value, schema, or stored
file.

## Translation-Key Contract

Future keys use dot-separated namespaces and lowercase `snake_case` segments.
Keys describe semantic concepts, not complete English prose. A key must not use
a DOM ID as its only meaning, an array index, an embedded locale name, or a
full English sentence.

Recommended namespaces are:

```text
common.*
app.*
device.*
resource.*
run.*
measurement.*
trigger.*
live_data.*
status.*
support.*
validation.*
error.*
accessibility.*
execution.*
diagnostics.*
output.*
supported_devices.*
theme.*
locale.*
```

Representative keys include:

```text
resource.scan_button
resource.scanning
run.setup_heading
measurement.auto_range
trigger.option.software_custom
status.software_trigger_queued
support.reason.pending_live_validation
error.trigger_metadata_invalid_json
accessibility.collapse_device_resource
```

Parameterized concepts such as `resource.scan_result_count`,
`live_data.recent_sample_summary`, and `validation.interval_range` receive
named values. Existing namespaces such as `diagnostics.*` (SCPI Error Queue),
`output.*` (CSV format/time columns), `supported_devices.*`, `execution.*`,
`theme.*`, and `locale.*` are part of the contract; add new keys to the
namespace that owns the surface.
Interpolation values are inserted as text, never HTML. Unknown parameters must
not execute markup or script. Plural-sensitive messages must not be assembled
with fragile string concatenation.

English must define every maintained key. A missing `zh-TW` key falls back to
English. A missing English key is a contract and test failure. Unknown keys
remain diagnosable and must not silently render an empty string. The runtime
provides lookup, fallback, and interpolation; static HTML bindings, dynamic
message keys, and language selection use this same contract.

## User-Visible Text Inventory

### Classification

| Treatment | Meaning |
| --- | --- |
| `translate` | Browser-owned presentation text receives a locale entry. |
| `translate_with_canonical_token` | Explanatory text is translated while the embedded/submitted technical token stays canonical. |
| `preserve_raw` | Diagnostic, unknown backend text, metadata, path, or raw data stays visible in its original form. |
| `machine_value` | A value used by logic, transport, storage, API, DOM, or schema is never translated. |
| `not_user_visible` | Internal selector, source marker, console diagnostic, or metadata not rendered in the product UI. |
| `out_of_scope` | User-visible content outside browser localization, such as the Windows launcher. |

The catalogs and bindings are authoritative for exact keys; this inventory
records which surface owns which presentation and how it is treated. Identical
text is consolidated where its source locations and surfaces are listed
together. `--`, punctuation-only collapse glyphs, numeric values, units,
IDs, `name`, `value`, and `data-*` attributes are not translation prose.

### `static/index.html`

| Source | Surface/function | Current literal or pattern | Content type | Display treatment | Key or namespace |
| --- | --- | --- | --- | --- | --- |
| `index.html` | Document and toolbar | `Meters Tool` (title and heading) | product name | `translate_with_canonical_token` (name preserved) | `app.title` |
| `index.html` | Toolbar subtitle | `Unofficial Tool` | visible text | `translate` | `app.unofficial_tool` |
| `index.html` | Toolbar controls | `Appearance`; `System`/`Light`/`Dark`; `Language`; `English`/`繁體中文`; `Help` | labels/options/button/ARIA | `translate` | `app.appearance`, `theme.*`, `app.language`, `locale.display_*`, `app.help`, `accessibility.switch_theme_*`, `accessibility.switch_language_*` |
| `index.html` | Supported devices | `Supported devices`; description; `Model`; `Connections`; backend filter `System VISA`/`PyVISA-py` | button/panel/table/filter | `translate`; `PyVISA-py` token preserved | `supported_devices.*`, `device.visa_backend`, `device.system_visa`, `accessibility.supported_devices` |
| `index.html` | VISA backend selector | `VISA Backend`; `System VISA`; `PyVISA-py` | label/options | `translate`; backend tokens preserved | `device.visa_backend`, `device.system_visa` |
| `index.html` | SCPI Error Queue | `SCPI Error Queue`; `Max reads`; `Read Error Queue` | heading/label/button | `translate` | `diagnostics.heading`, `diagnostics.max_reads_label`, `diagnostics.read` |
| `index.html` | Output Settings | `Output Settings`; `CSV format`; `Data`; `Full`; `Time columns`; `Elapsed time (s)`; `Sample interval Δt (s)`; time note | heading/labels/options/note | `translate_with_canonical_token` for CSV | `output.*` |
| `index.html` | Custom overflow controls | `Infinite trigger count`; `Monitor overflow`; `Stop on overflow`; buffer overflow risk warning title and paragraphs | checkboxes/warning | `translate` | `trigger.trigger_count_infinite`, `trigger.monitor_overflow`, `trigger.stop_on_overflow`, `trigger.buffer_risk.*` |
| `index.html` | Device section | `Device / Resource`; `No resource / not scanned / Auto-detect` | heading/empty summary | `translate` | `device.resource_heading`, `device.summary_empty` |
| `index.html` | Device options | `Device options` in heading, `title`, and `aria-label` | visible/accessibility | `translate` | `device.options`, `accessibility.device_options` |
| `index.html` | Execution mode | `Execution mode`; `Real`; `Simulate`; `Dry-run` | label/radio options | `translate` | `execution.heading`, `execution.real`, `execution.simulate`, `execution.dry_run` |
| `index.html` | Model selector | `Expected model`; `Simulation model`; `Planning model`; `Auto-detect`; `Require 34460A`; `Require 34461A` | label/options | `translate_with_canonical_token` | `device.expected_model`, `device.simulation_model`, `device.planning_model`, `device.auto_detect`, `device.require_model` |
| `index.html` | Model help | `Auto-detect uses ... runtime driver.` | help text | `translate_with_canonical_token` | `device.expected_model_help` |
| `index.html` | Support summary | `Model support`; `Loading support status`; `Open`; `Limits`; `Pending` | headings/initial state | `translate` | `support.heading`, `support.loading`, `support.open`, `support.limits`, `support.pending` |
| `index.html` | Device collapse | `Collapse Device / Resource` | `aria-label` | `translate` | `accessibility.collapse_device_resource` |
| `index.html` | Resource controls | `VISA resource`; `Waiting Scan`; `Live resource`; `Scan to load live resources`; `Scan Device` | labels/placeholder/option/button | `translate_with_canonical_token` for VISA; otherwise `translate` | `resource.*` |
| `index.html` | Run panel | `Run Setup`; `Software current-dc` | heading/initial summary | `translate_with_canonical_token` | `run.setup_heading`, `run.summary_initial` |
| `index.html` | CSV control | `CSV output`; `CSV path`; `(Optional)`; `Select`; `Default` | checkbox/label/marker/button/placeholder | `translate_with_canonical_token` for CSV; otherwise `translate` | `run.csv_output`, `run.csv_path`, `common.optional`, `common.select`, `common.default` |
| `index.html` | Run selectors | `Measurement`; `Trigger mode` | labels | `translate` | `measurement.heading`, `trigger.mode` |
| `index.html` | Run limits | `Timeout ms`; `Trigger timeout ms`; `Max samples`; `Default: 5000`; `Default: 10000`; `Default: Unlimited` | labels/placeholders | `translate_with_canonical_token` | `run.timeout_ms`, `trigger.timeout_ms`, `run.max_samples`, `common.default_5000`, `common.default_10000`, `common.default_unlimited` |
| `index.html` | Measurement panel | `Measurement options`; `Auto range, auto zero` | heading/initial summary | `translate` | `measurement.options_heading`, `measurement.summary_initial` |
| `index.html` | Range controls | `Auto range`; `Range`; initial `A` unit | label/unit | label `translate`; unit `machine_value` | `measurement.auto_range`, `measurement.range` |
| `index.html` | Measurement controls | `Auto zero`; `NPLC`; `AC filter`; `Gate time`; `Timeout`; `Current terminal` | labels | `translate_with_canonical_token` where technical | `measurement.*` |
| `index.html` | DCV/VM controls | `DCV input Z`; `Default`; `10M`; `Auto`; `VM Comp slope`; `Leave unchanged`; `Pos`; `Neg` | labels/options | `translate_with_canonical_token` | `measurement.dcv_input_z`, `measurement.vm_comp_slope`, `common.*` |
| `index.html` | Trigger panel | `Trigger options`; `Software trigger ready`; `Timer trigger` | heading/summary/label | `translate` | `trigger.options_heading`, `trigger.summary_initial`, `trigger.timer` |
| `index.html` | Custom trigger | `Trigger count`; `Sample count`; `Buffer drain size`; `Default: No limit`; `Allow buffer risk` | labels/placeholder | `translate` | `trigger.trigger_count`, `trigger.sample_count`, `trigger.buffer_drain_size`, `trigger.allow_buffer_risk` |
| `index.html` | Hardware trigger | `HW delay s`; `HW slope`; `Neg`; `Pos`; `Default: 0` | labels/options/placeholder | `translate_with_canonical_token` | `trigger.hardware_delay_s`, `trigger.hardware_slope`, `common.negative`, `common.positive` |
| `index.html` | Software trigger | `SW min interval ms`; `SW queue max`; `Default: 0 (Disabled)` | labels/placeholders | `translate_with_canonical_token` | `trigger.software_min_interval_ms`, `trigger.software_queue_max`, `common.default_disabled` |
| `index.html` | Timer/metadata | `Timer interval s`; `Trigger metadata JSON`; `{"batch":"A1"}` | labels/example placeholder | labels `translate_with_canonical_token`; example `preserve_raw` | `trigger.timer_interval_s`, `trigger.metadata_json` |
| `index.html` | Live data header | `Live data`; `No samples captured` | heading/empty state | `translate` | `live_data.heading`, `live_data.no_samples` |
| `index.html` | Run metrics | `State`; `Sample`; `Errors`; `Overflow`; `Data integrity`; hidden `CSV`; `Idle`; `Not monitored`; `Unknown`; hidden `Default` | labels/defaults | labels/defaults `translate`; CSV token and raw `csv_enabled`/`csv_path` field names preserved | `status.state`, `status.sample`, `status.errors`, `status.overflow`, `status.integrity`, `status.idle`, `status.overflow_off`, `status.integrity_unknown`, `common.default` |
| `index.html` | State indicators | `WebUI State`; `Command State`; `Live State` and their values | indicator labels/values | `translate` | `live_data.indicator_*` |
| `index.html` | Run controls | `Start`; `Preview plan`; `Trigger`; `Stop`; `Open CSV` | buttons | `translate_with_canonical_token` for CSV; otherwise `translate` | `run.start`, `execution.preview_plan`, `trigger.send`, `run.stop`, `run.open_csv` |
| `index.html` | Latest sample | `Latest`; `Time UTC+8`; `Trigger` | labels | `translate_with_canonical_token` for UTC+8 | `live_data.latest`, `live_data.time_utc_plus_8`, `trigger.heading` |
| `index.html` | Trend section | `Trend`; `Scale mode`; `Auto deviation`; `Auto absolute`; `Manual span`; `Range step` | heading/labels/options | `translate` | `live_data.trend`, `live_data.scale_mode`, `live_data.scale.*` |
| `index.html` | Trend help | `Range step disabled because Auto range is on.`; `0.01`; `Live sample value trend`; `Waiting for samples` | help/placeholder/ARIA/empty state | text `translate`; numeric placeholder `machine_value` | `live_data.range_step_auto_range`, `accessibility.live_sample_trend`, `live_data.waiting_samples` |
| `index.html` | Statistics | `Statistics`; `Live sample statistics`; `Min`; `Average`; `Max`; `Span`; `Std dev`; `Sample` | heading/ARIA/labels | `translate` | `live_data.statistics`, `accessibility.live_sample_statistics`, `live_data.stat.*` |
| `index.html` | Recent table | `Recent samples`; `Recent live samples`; `Seq`; `Time UTC+8`; `Value`; `Unit`; `Trigger`; `Status`; `Details`; `No samples captured` | heading/ARIA/columns/empty state | `translate_with_canonical_token` where technical | `live_data.recent_samples`, `accessibility.recent_live_samples`, `live_data.column_*` |
| `index.html` | Sample details | `Sample details`; `No sample selected`; `Close sample details`; visible `X` | label/state/ARIA | `translate` (`X` remains glyph) | `live_data.sample_details`, `live_data.no_sample_selected`, `accessibility.close_sample_details` |
| `index.html` | Status panel | `Status`; `Show Details`; `Status log` | heading/button/ARIA | `translate` | `status.heading`, `status.show_details`, `accessibility.status_log` |
| `index.html` | Dry-run result | `Dry-run plan`; completion status and raw Core plan JSON | heading/status/raw machine data | heading/status `translate`; plan JSON `preserve_raw` | `execution.plan_result`, `execution.plan_completed` |
| `index.html` | Contract attributes | IDs, form names/values, `data-*` scopes, units, `lang="en"` baseline | machine/DOM contract | `machine_value` | none |

### `static/app.js`

| Source | Surface/function | Current literal or pattern | Content type | Display treatment | Key or namespace |
| --- | --- | --- | --- | --- | --- |
| `app.js` | Collapse controls | `Collapse Device / Resource`; `Expand Device / Resource`; `-`; `+` | ARIA/glyph | labels `translate`; glyphs `not_user_visible` prose | `accessibility.collapse_device_resource`, `accessibility.expand_device_resource` |
| `app.js` | Resource summary | `not scanned`; `live {model}`; `live selected`; `Auto-detect`; `No resource`; `{resource} / ...` | dynamic summary | `translate_with_canonical_token` | `device.resource_summary`, `resource.not_scanned`, `resource.live_model`, `resource.live_selected`, `resource.no_resource`, `device.auto_detect` |
| `app.js` | Inference notice | `No registered model matched this instrument; Core will reject unsupported live runs.` | browser log | `translate_with_canonical_token` | `resource.model_inference_failed` |
| `app.js` | Scan progress/results | `Scanning live resources...`; `Select live resource`; `No live resources found`; `Live resources found: {count}` | log/options/count template | `translate` | `resource.scanning`, `resource.select_live`, `resource.no_live_resources`, `resource.scan_result_count` |
| `app.js` | Scan option | `{resource} ({status}: {detail})` | dynamic result | wrapper `translate`; resource/status/detail `preserve_raw` | `resource.option_with_detail` |
| `app.js` | Scan warning | `Stop the active run before scanning resources.` | browser log | `translate` | `status.active_run_scan_blocked` |
| `app.js` | CSV selection | `Opening CSV folder selector...`; `CSV path selected: {path}`; `CSV folder selection cancelled` | log/path template | wrapper `translate`; path `preserve_raw` | `run.opening_csv_folder_selector`, `run.csv_path_selected`, `run.csv_folder_selection_cancelled` |
| `app.js` | Range-step notice | `Range step disabled because Auto range is on.` | dynamic help | `translate` | `live_data.range_step_auto_range` |
| `app.js`, `status.js` | Active-run warnings | `A run is already active. Stop it before starting another run.`; `Stop the active run before scanning resources.` | browser log | `translate` | `status.active_run_start_blocked`, `status.active_run_scan_blocked` |
| `app.js` | Start validation | `Select or enter a VISA resource before Start`; `Check highlighted run settings before Start` | browser validation/log | `translate_with_canonical_token` | `validation.visa_resource_required`, `validation.check_run_settings` |
| `app.js` | Open CSV result | `Opened CSV: {path}` | log/path template | wrapper `translate`; path `preserve_raw` | `run.opened_csv` |
| `app.js` | Raw caught error | `error.message` from scan, capability, CSV, Start, Trigger, Stop, Open CSV, initial load | unknown diagnostic | `preserve_raw` | none; optional translated wrapper only |
| `app.js` | API and command values | endpoint strings, `software_trigger`, request field names, raw `latest_status === "software trigger queued"` | logic/API contract | `machine_value` | none |

### `static/run_form.js`

| Source | Surface/function | Current literal or pattern | Content type | Display treatment | Key or namespace |
| --- | --- | --- | --- | --- | --- |
| `run_form.js` | Availability reasons | `Not available for current transport/backend scope`; `Not supported by model`; `Pending live validation` | option title/reason | `translate` | `support.reason.*` |
| `app.js`, `run_form.js` | Resource support labels | supported / unavailable / unsupported connection / unsupported model labels on scanned resources | option label | `translate` | `resource.support.*` |
| `app.js` | Supported devices panel | Vendor/Model/Connections rows from Core metadata; independent backend filter | table/filter | labels `translate`; vendor/model/connection values `preserve_raw`/`machine_value` | `supported_devices.*`, `device.visa_backend`, `device.system_visa` |
| `app.js` | Error Queue result | reading, no-error, max-reads, dry-run, partial-failure and failure summaries | status log/details | `translate_with_canonical_token`; raw error codes/messages preserved | `diagnostics.*` |
| `run_form.js` | Feature options | `{label} — {reason}`; option `title={reason}` | label/title template | `translate_with_canonical_token` | `support.unavailable_option` |
| `run_form.js` | Measurement options | `{Capitalize(canonical measurement)} ({unit})` | dynamic label | `translate_with_canonical_token` | `measurement.option.*`, `measurement.option_label` |
| `run_form.js` | Trigger options | capitalized canonical trigger mode | dynamic label | `translate_with_canonical_token` | `trigger.option.*`, `trigger.option_label` |
| `run_form.js` | Interval validity | `Use 0 to disable throttling, or use {min}-{max} ms.` | custom validity/template | `translate_with_canonical_token` | `validation.interval_range` |
| `run_form.js` | Metadata errors | `Trigger metadata must be valid JSON object`; `Trigger metadata must be a JSON object` | browser error | `translate_with_canonical_token` | `error.trigger_metadata_invalid_json`, `error.trigger_metadata_not_object` |
| `run_form.js` | Auto Zero options | `On`; `Off`; `Once` | dynamic options | `translate` | `common.on`, `common.off`, `measurement.auto_zero_once` |
| `run_form.js` | AC filter options | `{value} Hz`; `Keep current setting` | dynamic options | label `translate`; value/unit `machine_value` | `measurement.value_hz`, `measurement.keep_current_setting` |
| `run_form.js` | Gate/timeout/terminal | `{value} s`; `Auto`; `1 s`; `Default`; `{value} A` | dynamic options | labels `translate`; values/units `machine_value` | `measurement.value_seconds`, `common.auto`, `common.default`, `measurement.terminal_value` |
| `run_form.js` | Range/NPLC | `Select range`; Core `range_options[].label`; numeric NPLC labels | options | prompt `translate`; Core label `translate_with_canonical_token`; numbers `machine_value` | `measurement.select_range` (Core range labels preserved) |
| `run_form.js` | Run summary | `{Mode} / {measurement} / max {count}` | panel summary | `translate_with_canonical_token` | `run.summary` |
| `run_form.js` | Measurement summary | `Auto range`; `Manual range`; `Auto zero {value}`; `NPLC {value}`; `AC Filter >{value} Hz`; `AC Band {value} Hz`; `Gate {value} s`; `Timeout {value}`; `Terminal {value} A` | dynamic summary fragments | `translate_with_canonical_token` | `measurement.summary.*` |
| `run_form.js` | Trigger summary | `Timer {value|unset} s`; `{Mode} trigger`; `unset` | dynamic summary | `translate_with_canonical_token` | `trigger.summary.timer`, `trigger.summary.mode`, `common.unset` |
| `run_form.js` | App subtitle | `Unofficial Tool v{version}` / `Unofficial Tool` | dynamic title | `translate_with_canonical_token` | `app.unofficial_tool_version`, `app.unofficial_tool` |
| `run_form.js` | Support fallback | `selected model`; `Support status unavailable.`; `unknown`; `unspecified transport`; `unspecified backend` | fallback prose/tokens | prose `translate`; unknown machine tokens `preserve_raw` | `support.summary.*` |
| `run_form.js` | Auto-detect support | `Auto-detect: showing {profile} fallback capability view until Start or Scan detects IDN. {note} ({validation}, {transport}/{backend})` | dynamic support template | `translate_with_canonical_token`; raw fields preserved | `support.summary.auto_detect_status` |
| `run_form.js` | Explicit support | `{model}: {status_text} ({validation}, {transport}/{backend})` | dynamic support template | wrapper `translate`; existing prose fallback/raw tokens preserved | `support.summary.profile_status` |
| `run_form.js` | Support lists | comma-joined `open_workflows`, `limits`, `pending`; empty `None` | server prose/fallback | semantic keys preferred; positionally matched prose remains authoritative fallback; `None` `translate` | `support.summary.none`, `support.*` |
| `run_form.js` | Model selector | `Auto-detect`; `Require {model}` | dynamic options | `translate_with_canonical_token` | `device.auto_detect`, `device.require_model` |
| `run_form.js` | Canonical logic | measurement/trigger/model/status/backend values, payload keys, scope comparisons, `en-US` numeric formatting | machine/runtime logic | `machine_value` | none |

### `static/status.js`

| Source | Surface/function | Current literal or pattern | Content type | Display treatment | Key or namespace |
| --- | --- | --- | --- | --- | --- |
| `status.js` | Before unload | `A measurement run is active. Refreshing or closing the page will not stop it.` | browser warning | `translate` | `status.active_run_unload_warning` |
| `status.js` | Detail toggle | `Show Details`; `Hide Details` | button text | `translate` | `status.show_details`, `status.hide_details` |
| `status.js` | State display | capitalized raw `status.state`, default `idle` | known/unknown status | known values `translate`; unknown `preserve_raw` | known-state `status.*` keys |
| `status.js` | Default CSV | `Default` | fallback display | `translate` | `common.default` |
| `status.js` | Control warnings | active-run and stop-before-scan warnings | browser log | `translate` | `status.active_run_start_blocked`, `status.active_run_scan_blocked` |
| `status.js` | SSE fallback | `SSE unavailable, falling back to polling`; `SSE connection lost, falling back to polling` | browser log | `translate_with_canonical_token` | `status.sse_unavailable_polling`, `status.sse_connection_lost_polling` |
| `status.js` | Known statuses | `idle`; `waiting trigger`; `waiting software custom trigger`; `software trigger queued` | raw logic/status | comparisons `machine_value`; rendered known label `translate` | `status.idle`, `status.waiting_trigger`, `status.waiting_software_custom_trigger`, `status.software_trigger_queued` |
| `status.js` | Backend status log | `latest_status` after capitalization | backend text | known status display `translate`; unknown text `preserve_raw` | `status.*` where known |
| `status.js` | Fatal/cleanup | raw `fatal_error`; raw `cleanup_status` | diagnostic | `preserve_raw` | optional translated labels only |
| `status.js` | Raw details | `JSON.stringify(status, null, 2)` | raw status JSON | `preserve_raw` | none |
| `status.js` | SSE parse console error | `Failed to parse SSE data:` | developer console | `not_user_visible` | none |
| `status.js` | Protocol values | `run-status`, endpoint, trigger modes, run IDs, de-duplication keys | control logic | `machine_value` | none |

Status suppression, de-duplication, and control logic must continue to use raw
machine status values. Translation occurs only after those decisions are
complete. Unknown backend status or error text remains visible in its original
form.

### `static/live_data.js`

| Source | Surface/function | Current literal or pattern | Content type | Display treatment | Key or namespace |
| --- | --- | --- | --- | --- | --- |
| `live_data.js` | Recent count | `{count}/{capacity} recent samples`; `No samples captured` | count/empty state | `translate` | `live_data.recent_sample_summary`, `live_data.no_samples` |
| `live_data.js` | Latest/stat values | formatted value plus unit; `#{sequence}`; `--` | numeric/template | number presentation locale-aware later; unit/sequence `machine_value` | `live_data.selected_sample` |
| `live_data.js` | Chart empty/labels | `Waiting for samples`; `Auto deviation`; `Auto absolute`; `Manual span`; `Range step` | state/mode label | `translate` | `live_data.waiting_samples`, `live_data.scale.*` |
| `live_data.js` | Range availability | `Range step disabled because Auto range is on.`; `Range step requires Auto range off and a selected manual Range.` | help/status | `translate` | `live_data.range_step_auto_range`, `live_data.range_step_requires_manual_range` |
| `live_data.js` | Auto absolute info | `Auto absolute: Range {min} to {max}` | chart template | `translate_with_canonical_token` | `live_data.scale_info.auto_absolute` |
| `live_data.js` | Range-step info | `Range step: Center {center} / Span {span} / Grid {grid}` | chart template | `translate_with_canonical_token` | `live_data.scale_info.range_step` |
| `live_data.js` | Manual-span info | `Manual span: Center {center} / Span {span}`; `Manual span requires a positive value` | chart template/validation | `translate_with_canonical_token` | `live_data.scale_info.manual_span`, `live_data.scale_info.manual_span_invalid` |
| `live_data.js` | Auto-deviation info | `Auto deviation: Center {center} / Grid {grid}` | chart template | `translate_with_canonical_token` | `live_data.scale_info.auto_deviation` |
| `live_data.js` | Table empty/details | `No samples captured`; `Details`; `Toggle details for sample {sequence}` | state/button/ARIA | `translate` | `live_data.no_samples`, `live_data.column_details`, `accessibility.toggle_sample_details` |
| `live_data.js` | Selected sample | `No sample selected`; `Sample #{sequence}` | state/template | `translate_with_canonical_token` | `live_data.no_sample_selected`, `live_data.selected_sample` |
| `live_data.js` | Selected metadata | JSON with `sequence`, `trigger_metadata`, `measurement_metadata` | raw schema/data | `preserve_raw` | none |
| `live_data.js` | Sample-provided fields | `unit`, `status`, `trigger_source`, timestamp, value | runtime data | `preserve_raw`; known status may receive display mapping only | none/`status.*` |
| `live_data.js` | Units/scale tokens | `A`, `V`, `Ohm`, `uA`, `mA`, `uV`, `mV`, `MOhm`, `kOhm`; scale-mode values; sequence/data attributes | technical/machine | `machine_value` | none |
| `live_data.js` | Number/time format | current `en-US` number formatting and `YYYY-MM-DD HH:MM:SS` slicing | display formatting | `translate_with_canonical_token`; must not alter raw data | none (formatting only) |
| `live_data.js` | Internal marker | `window.__KEYSIGHT_LIVE_DATA_SCALE_MODES__` | test/internal marker | `not_user_visible` | none |

### `static/api.js`

| Source | Surface/function | Current literal or pattern | Content type | Display treatment | Key or namespace |
| --- | --- | --- | --- | --- | --- |
| `api.js` | HTTP detail string | server `detail` string | raw server diagnostic | `preserve_raw` | none |
| `api.js` | Validation array | `{loc}: {msg}` joined by `; ` | raw validation diagnostic/wrapper | location/message `preserve_raw`; punctuation wrapper may be localized only without loss | none |
| `api.js` | Structured detail | `JSON.stringify(detail)` | raw diagnostic | `preserve_raw` | none |
| `api.js` | Browser fallback | HTTP `statusText` when no usable `detail`, `message`, or `reason` exists | browser/platform diagnostic | `preserve_raw` | no wrapper key |
| `api.js` | Invalid response body | JSON parse exception exposed through caught `error.message` | browser/platform diagnostic | `preserve_raw` | no wrapper key |
| `api.js` | Command-envelope diagnostics | non-empty `message`, then non-empty `reason`, are selected after `detail`; `error` remains machine data | machine fields/raw diagnostic | exact known messages may use browser presentation keys; unknown reasons `preserve_raw` | `error.command_no_active_run`, `error.command_not_ready` where exact known |
| `api.js` | Protocol | `Content-Type`, JSON parsing, response status behavior | HTTP contract | `machine_value` | none |

### Other Static Modules

| Source | Surface/function | Current literal or pattern | Content type | Display treatment | Key or namespace |
| --- | --- | --- | --- | --- | --- |
| `locale_ui.js` | Language button, Help path | current-locale label; destination-locale accessible name; `/help/` vs `/help/webui.zh-TW.html` | button/ARIA/path | labels `translate`; paths `machine_value` | `locale.display_*`, `accessibility.switch_language_*`, `app.help` |
| `theme_ui.js` | Appearance button | `System`/`Light`/`Dark`; destination-theme accessible name | button/ARIA | `translate` | `theme.*`, `accessibility.switch_theme_*` |
| `dom_i18n.js` | Static bindings | `data-i18n`, `data-i18n-placeholder`, `data-i18n-title`, `data-i18n-aria-label` | binding attributes | `machine_value` | none |
| `presentation_i18n.js` | Dynamic presentation mapping | known status/support/indicator values mapped to keys; unknown values raw | presentation mapping | known `translate`; unknown `preserve_raw` | `status.*`, `support.*`, `live_data.indicator_*` |
| `run_form_payload.js` | Payload assembly | request field names and canonical values only | API contract | `machine_value` | none |
| `run_form_support.js` | Capability/support derivation | canonical measurement/trigger/backend values; support-scope comparisons | logic | `machine_value` | none |
| `live_chart_math.js` | Chart scale math | scale-mode values and numeric ranges only | logic | `machine_value` | none |

### Browser-Facing Python

| Source | Surface/function | Current literal or pattern | Content type | Display treatment | Key or namespace |
| --- | --- | --- | --- | --- | --- |
| `_web_payloads.py` | Common support note | `Live runtime model is selected from detected *IDN?.` | API presentation prose | existing text `preserve_raw`; additive semantic key | `support.runtime_driver.detected_idn` |
| `_web_payloads.py` | 34460A status | `USB/system-VISA full-suite validated.` | API presentation prose | existing text fallback plus semantic key | `support.status.usb_system_visa_validated` |
| `_web_payloads.py` | 34460A open workflows | `immediate`; `software`; `software timer`; `custom buffered`; `Frequency`; `Period` | API presentation list | existing prose fallback plus positional semantic keys | `support.workflow.*` |
| `_web_payloads.py` | 34460A limits | `no 10 A current path`; `no current-terminal selection`; `1000-reading memory limit`; `no base-profile external trigger support` | API presentation list | existing prose fallback plus positional semantic keys | `support.limit.*` |
| `_web_payloads.py` | 34460A pending | `LAN/TCPIP system-VISA validation`; `LAN/TCPIP pyvisa-py @py validation` | API presentation list | existing prose fallback plus positional semantic keys | `support.pending.*` |
| `_web_payloads.py` | 34461A status | `Full-suite validated ... LAN/pyvisa-py @py.` | API presentation prose | existing text fallback plus semantic key | `support.status.profile_workflows_validated` |
| `_web_payloads.py` | 34461A open workflow | preceding common items plus `external trigger workflows` | API presentation list | existing prose fallback plus positional semantic keys | `support.workflow.external_trigger` |
| `_web_payloads.py` | Unknown profile | `Live support is not open for this profile.` | API presentation prose | existing text fallback plus semantic key | `support.status.not_open` |
| `_web_payloads.py` | Display identity | `Auto-detect`, model tokens, `display_model`; range labels from Core | display/canonical mix | wrapper `translate`; tokens `machine_value` | `device.auto_detect` (Core range labels preserved) |
| `_web_payloads.py` | Support metadata | `status_text`, `runtime_driver_note`, `open_workflows`, `limits`, `pending`; validation/transport/backend/feature fields | API fields | field names and policy values `machine_value`; prose remains fallback | none |
| `_web_payloads.py` | Sample payload | sample status, unit, resource, metadata and all JSON keys | runtime schema/data | keys `machine_value`; data `preserve_raw` | none |
| `web_ui.py` | Resource scan | `live` / `stale` status and Core `verify_resource()` detail | API machine status/raw diagnostic | status `machine_value`; detail `preserve_raw` | display wrapper under `resource.*` |
| `web_ui.py` | Run admission | `a run is already active`; `resource is required`; request/model-mode JSON-object errors | API errors | preserve existing raw diagnostic; browser may translate known wrapper | `error.run_active`, `error.resource_required`, `error.request_json_object`, `error.model_mode_unsupported` |
| `web_ui.py` | Field validation | `hw_trigger_slope ...`; `vm_comp_slope ...`; `auto_zero ...`; `dcv_input_impedance ...` | API/Core-bound validation | `preserve_raw` including field/canonical values | optional `validation.*` browser wrappers |
| `web_ui.py` | Command admission | `no active run`; `run is not ready`; command validation messages; `queue_full`; `rate_limited` | command envelope text/reasons | fields/reasons `machine_value`; message `preserve_raw` | optional `error.command_*` |
| `web_ui.py` | Run statuses | `starting`; `ready`; `software trigger queued`; `stop requested`; `recording stopped`; `idle`; state values | raw status/state | `machine_value` for logic; known display translation later | `status.*` |
| `web_ui.py` | CSV open | `run is still active`; `no completed CSV available`; `CSV file not found` | API errors | `preserve_raw`; browser wrapper may translate | `error.csv_run_active`, `error.csv_unavailable`, `error.csv_not_found` |
| `web_ui.py` | CSV selection | `folder selection unavailable`; `folder selection dialog is unavailable`; Tk native dialog (no PowerShell); dialog title `Select CSV output folder` | API/backend dialog | API diagnostic `preserve_raw`; native dialog text outside browser presentation | `error.csv_folder_selector_unavailable` / `out_of_scope` dialog |
| `web_ui.py` | JSON/HTTP errors | `malformed JSON: {error}`; Pydantic detail arrays; arbitrary `str(exc)` | API diagnostic | `preserve_raw` | no wrapper key |
| `web_ui.py` | IDN mismatch | `Selected model {selected} does not match ... Select {connected} or rescan the device.` | browser-visible API error | `translate_with_canonical_token` when recognized; raw fallback otherwise | `error.model_idn_mismatch` |
| `web_ui.py` | Core events/errors | event messages, `fatal_error`, result reason, exception type/detail | backend/Core diagnostic | `preserve_raw` | none |
| `web_ui.py` | Cleanup aggregation | Core prefixes and semicolon-joined cleanup messages | raw diagnostic/control matching | matching `machine_value`; rendered text `preserve_raw` | optional labels only |
| `web_ui.py` | Framework/internal text | FastAPI title, missing cachebuster error, dependency-install error, CLI parser/log formats | not product browser surface | `not_user_visible` | none |
| `_run_manager.py` | Run/diagnostic admission | run-state values, Error Queue result fields (`termination`, `queue_cleared`, `errors`, `partial_result`), admission errors | API fields/raw diagnostic | fields/states `machine_value`; messages `preserve_raw` | `diagnostics.*` for browser summaries |
| `_desktop_host.py` | Desktop host lifecycle | JSONL lifecycle events (`ready`, `shutdown_incomplete`), loopback URL | private protocol | `machine_value` / `not_user_visible` | none |
| `_desktop.py` | Native folder picker / Open CSV | Tk dialog title `Select CSV output folder`; unavailable-dialog errors (no PowerShell) | native dialog/API error | dialog text `out_of_scope`; API error `preserve_raw` | `error.csv_folder_selector_unavailable` |
| `launcher.py` | Windows launcher | window title, Port/URL/Start/Quit, status and error messages | separate GUI | `out_of_scope` | none |
| `__init__.py`, `__main__.py` | Package/entry point | module description and execution plumbing | internal | `not_user_visible` | none |

### Checked Sources With No Visible Text

| Source | Finding | Treatment |
| --- | --- | --- |
| `static/styles.css` | No CSS-generated `content` or other user-visible literal; comments and style tokens only. | `not_user_visible` |
| `static/dom.js` | DOM selectors and exported references only; no rendered prose. | `not_user_visible` |
| Other files under `src/meters_tool_webui/` | Python files are inventoried above (`web_ui.py`, `_web_payloads.py`, `_run_manager.py`, `_run_request.py` request normalization, `_desktop_host.py`, `_desktop.py`, `launcher.py`, package entry files); launcher text is out of browser scope and entry/normalization files contain no browser presentation. | as listed above |

## Dynamic Status And Error Policy

Raw and display values are separate:

1. Normalize, compare, suppress, and de-duplicate using raw machine values.
2. Translate a known status only when rendering it.
3. Preserve unknown status text.
4. Preserve unknown Core/backend exception details.
5. Translate known browser-authored wrapper messages when a key exists.
6. Keep raw status JSON raw.
7. Never hide an error because lookup, interpolation, or translation failed.
8. Never let translation change run-state or button-enable logic.

Examples of raw values include `idle`, `running`, `completed`,
`waiting trigger`, `waiting software custom trigger`, and
`software trigger queued`. Their localized labels are presentation only. This
contract does not define a localized Core status schema.

## Capabilities And Support-Summary Strategy

Existing English API fields remain for backward compatibility. Support-summary
responses add
semantic translation-key metadata without accepting a locale parameter just to
translate prose. The server does not return different support-policy behavior
by locale. The frontend uses recognized semantic keys when available and keeps
existing English prose as fallback.

The smallest additive shape is to add siblings inside `support_summary`:

```text
status_key
runtime_driver_note_key
open_workflow_keys
limit_keys
pending_keys
```

These names map cleanly to the existing scalar `status_text` and
`runtime_driver_note` and the existing prose lists `open_workflows`, `limits`,
and `pending`. `support_summary.limit_keys` must not be confused with the
top-level numeric `limits` object. Key-list entries are semantic keys, never
array-index-derived key names; existing prose at the corresponding position is
the fallback. Existing prose controls list length and ordering; missing,
malformed, shorter, longer, or unknown key entries cannot hide prose or add
display entries.

Semantic keys are presentation metadata only. They cannot affect Product-open
support, pending status, exact-scope enforcement, model/profile selection,
measurement availability, trigger availability, or hard limits.

## Accessibility Requirements

The active localization control must:

- update `<html lang>`;
- keep visible text beside the globe icon and mark the SVG `aria-hidden`;
- give the language button an accessible destination-language label;
- show the current locale name as the visible text with a `lang` attribute
  matching that locale;
- use normal `<button>` keyboard behavior and preserve visible focus;
- localize placeholders, `title`, `aria-label`, empty states, and validation text;
- never use a flag icon to represent a language;
- never remove diagnostic detail needed by an operator.

## Terminology And Glossary

This glossary is the terminology contract, not the completed `zh-TW`
dictionary. Brand/product names and technical tokens stay intact inside an
otherwise translated explanation.

| English concept | Preferred zh-TW direction |
| --- | --- |
| Meters Tool | Keep untranslated |
| Keysight | Keep untranslated |
| Unofficial Tool | 非官方工具 |
| Device | 裝置 |
| VISA resource | VISA 資源 |
| Measurement | 量測 |
| Reading | 讀值 |
| Sample / captured sample | 取樣 |
| Sample count | 取樣數 |
| Trigger | 觸發 |
| Trigger mode | 觸發模式 |
| Software trigger | 軟體觸發 |
| External trigger | 外部觸發 |
| Timer trigger | 定時觸發 |
| Auto range control label | 自動量程（Auto range） |
| Auto range in prose and compact summaries | 自動量程 |
| Auto zero | 自動歸零 |
| Range | 量程 |
| Pending live validation | 等待實機驗證 |
| Not supported by model | 型號不支援 |
| Open | 已開放 |
| Limits | 限制 |
| Pending | 待驗證 |
| Start | 開始 |
| Stop | 停止 |
| Open CSV | 開啟 CSV |
| Cleanup status | 清理狀態 |
| Fatal error | 嚴重錯誤 |

Keep these tokens untranslated unless they occur in an explanatory phrase:

```text
VISA
SCPI
NPLC
IDN
CSV
JSON
JSONL
SSE
USB
LAN
TCPIP
pyvisa-py
system VISA
34460A
34461A
```

Context matters. `Open` in support policy means product-open (`已開放`), not
opening a file. `Reading` is a measured result, while `Sample count` is the
configured or captured quantity. `Range` means an instrument measurement range,
not a generic interval; validation intervals should use wording appropriate to
minimum/maximum bounds. `Status`, `state`, and support-policy status must not be
collapsed into one term when their meanings differ.

## Backend Selection Presentation

`device.visa_backend` and `device.system_visa` label the communication selector
and independent Supported devices viewing filter. `visa_library` values remain
empty (System VISA) or `@py`; `system_visa` and `pyvisa_py` are machine scopes.
Locale switching preserves both selections, form payloads, and active sessions.

The Supported devices panel presents Vendor/Model/Connections metadata from
Core (`supported_devices.*` labels; vendor, model, and connection values stay
canonical), and its backend filter only changes which connections are shown.
Scanned-resource support labels use `resource.support.*`; they are presentation
of Core support results and never authorize a run. The SCPI Error Queue surface
uses `diagnostics.*` for its heading, controls, and result summaries, while
raw error codes and messages stay raw.

## Localization Verification

Localization verification covers:

- exact English and `zh-TW` key-set parity and a complete English source locale;
- English fallback, missing-key diagnostics, and safe parameter interpolation;
- initial browser detection, saved-locale precedence, and invalid saved-locale fallback;
- manual toggle persistence, `<html lang>`, and language-button accessibility;
- active-run switching without runtime requests or state loss;
- unchanged form values and canonical payload values;
- unchanged raw status suppression, de-duplication, and control logic;
- unknown backend/status/error fallback with diagnostic content retained;
- additive-only semantic support keys and unchanged support-policy decisions;
- no translation of API, CSV, JSON, or JSONL schemas;
- no external network or CDN localization dependency.
