# Documentation Style Guide

Write for the reader's task. Preserve precise information rather than shortening at the expense of meaning.

| Document | Primary purpose |
| --- | --- |
| Root README | Overview, setup, quick start and documentation links |
| USER_GUIDE | Operator tasks, settings, results, troubleshooting and essential safety |
| Component README | Engineering behavior, API/CLI reference, development and validation |
| Supported Models | Exact support scope and instrument limits |
| Contracts and architecture | Authoritative interface and ownership definitions |

## Choose a useful structure

- Use short paragraphs for a single idea; two to four sentences is a guideline, not a hard limit.
- Use meaningful subheadings when a section contains different tasks or rules.
- Use numbered procedures for ordered actions and bullets for independent conditions.
- Use tables for comparisons, options and defaults; split large tables by purpose and move long exceptions outside cells.
- Use examples, diagrams or screenshots only when they explain something difficult to understand from text alone. Keep essential instructions available as text.
- Put safety warnings next to the relevant action. Do not hide them in collapsed content.
- Preserve exact commands, field names, numeric limits, conditions and distinctions between no-hardware and live behavior.

## UI terminology

- **Authority:** use the current [English catalog](../src/meters_tool_webui/static/locale_en.js),
  [Traditional Chinese catalog](../src/meters_tool_webui/static/locale_zh_tw.js), and actual
  control bindings as the source of truth. Do not maintain a second translation
  catalog in documentation. See [Localization Contract](webui/localization-contract.md).
- **Label form:** in the Traditional Chinese WebUI / Desktop user guide, use the
  actual Traditional Chinese label followed by the English label in
  parentheses, especially in tables, procedures, control paths, and first
  mentions within a section. Other Traditional Chinese guides retain their
  existing English-first convention. Later prose may use the Chinese label
  alone. If the localized label already contains the English or canonical
  token, avoid duplicating it unnecessarily.
- **Machine values are not translated:** distinguish UI labels from canonical
  values. For example, the trigger option 立即自訂（Immediate custom） uses the
  value `immediate-custom`. Keep command flags, API and JSON/CSV fields, SCPI
  commands, raw diagnostics, model IDs, and units unchanged. Keep names that
  are not localized (including Windows Launcher controls) as displayed;
  explain their meaning if needed.

## Review and synchronize

Keep English and Traditional Chinese meaning and organization aligned. Preserve existing public heading anchors where practical; check links after changing headings. Avoid duplicate sources of truth or prose-specific tests.

The [Help maintenance instructions](help/README.md) define generation and runtime ownership. Use supported Markdown structures for offline Help, verify rendering and links, and regenerate affected runtime assets rather than editing generated HTML. Follow [Testing Guidelines](testing-guidelines.md) and report any verification that was not run.
