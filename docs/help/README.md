# Help Maintenance

This document is for maintainers and contributors. It describes the current
source-of-truth and synchronization workflow for bundled offline Help.

## Sources and Presentation

Canonical Help content is maintained in these Markdown files:

- `docs/cli/USER_GUIDE.md`
- `docs/cli/USER_GUIDE.zh-TW.md`
- `docs/webui/USER_GUIDE.md`
- `docs/webui/USER_GUIDE.zh-TW.md`
- `docs/core/supported-models.md`
- `docs/core/supported-models.zh-TW.md`

Shared presentation sources are:

- `docs/help/template.html`
- `docs/help/help.css`

The generator is `scripts/generate_help.py`. It produces one complete flat
generated Help bundle in the requested output directory. Generate to a staging
directory first; do not run it directly into either tracked runtime Help
directory.

For example, on Windows PowerShell:

```powershell
uv run python scripts/generate_help.py `
    --output-dir .tmp_tests\generated_help
```

On other platforms:

```bash
uv run python scripts/generate_help.py --output-dir .tmp_tests/generated_help
```

After generation, synchronize only the files listed under
[Runtime Ownership](#runtime-ownership) below into the tracked runtime
directories: `cli.html` and `cli.zh-TW.html` go to the CLI directory,
`webui.html` and `webui.zh-TW.html` go to the WebUI directory, and
`supported-models.html`, `supported-models.zh-TW.html`, and `help.css` go to
both. Never hand-edit generated Help HTML.

## Runtime Ownership

CLI runtime Help in `src/meters_tool_cli/help/` owns:

- `cli.html`
- `cli.zh-TW.html`
- `supported-models.html`
- `supported-models.zh-TW.html`
- `help.css`

WebUI runtime Help in `src/meters_tool_webui/static/help/` owns:

- `webui.html`
- `webui.zh-TW.html`
- `supported-models.html`
- `supported-models.zh-TW.html`
- `help.css`

Desktop reuses WebUI Help and has no separate Help content set. Do not
recreate the removed legacy documentation HTML mirrors.

## Authoring Rules

The generator rejects a source instead of emitting a non-compliant page:

- Raw HTML is not allowed, except an explicit anchor carrying only `id`
  and/or `name` attributes (for example
  `<a id="section" name="section"></a>`). HTML shown inside code spans or
  fenced code blocks is example text and remains allowed.
- Link destinations must be a fragment, a relative path, or an
  `http://` / `https://` URL. Other schemes (such as `javascript:` or
  `data:`), absolute paths, and protocol-relative destinations are
  rejected. Images are rejected because the offline bundle contains no
  image resources.
- The template must contain each required `{{HELP_...}}` placeholder
  exactly once. Placeholder-shaped text in a document title or body is
  literal text and is not substituted.

Generation renders and validates all six pages before writing the bundle,
so a rejected source leaves the previous output untouched.

Validate the generated bundle and tracked runtime synchronization by running:

```bash
uv run python -m pytest tests/help/test_generate_help.py -q
```
