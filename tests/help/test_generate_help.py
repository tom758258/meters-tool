from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
GENERATOR_PATH = REPO_ROOT / "scripts" / "generate_help.py"
CSS_SOURCE = REPO_ROOT / "docs" / "help" / "help.css"

EXPECTED_OUTPUTS = {
    "cli.html",
    "cli.zh-TW.html",
    "webui.html",
    "webui.zh-TW.html",
    "supported-models.html",
    "supported-models.zh-TW.html",
    "help.css",
}


def run_generator(output_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(GENERATOR_PATH), "--output-dir", str(output_dir)],
        capture_output=True,
        text=True,
        check=False,
    )


def load_generator_module():
    spec = importlib.util.spec_from_file_location("generate_help", GENERATOR_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_generated_bundle_contract(tmp_path: Path) -> None:
    output_dir = tmp_path / "help"
    result = run_generator(output_dir)
    assert result.returncode == 0, result.stderr

    assert {item.name for item in output_dir.iterdir()} == EXPECTED_OUTPUTS

    en_pages = ["cli.html", "webui.html", "supported-models.html"]
    zh_pages = ["cli.zh-TW.html", "webui.zh-TW.html", "supported-models.zh-TW.html"]

    for name in en_pages:
        page_bytes = (output_dir / name).read_bytes()
        assert b"\r\n" not in page_bytes
        page = page_bytes.decode("utf-8")
        assert 'lang="en"' in page
        assert "{{HELP_" not in page
        assert 'href="help.css"' in page
        assert "<h1" in page

    for name in zh_pages:
        page_bytes = (output_dir / name).read_bytes()
        assert b"\r\n" not in page_bytes
        page = page_bytes.decode("utf-8")
        assert 'lang="zh-TW"' in page
        assert "{{HELP_" not in page
        assert 'href="help.css"' in page
        assert "<h1" in page

    generated_css = (output_dir / "help.css").read_bytes()
    assert b"\r\n" not in generated_css
    assert generated_css == CSS_SOURCE.read_bytes()


def test_internal_help_links_and_markdown_structures(tmp_path: Path) -> None:
    output_dir = tmp_path / "help"
    result = run_generator(output_dir)
    assert result.returncode == 0, result.stderr

    en_pages = [
        (output_dir / name).read_text(encoding="utf-8") for name in ("cli.html", "webui.html")
    ]
    zh_pages = [
        (output_dir / name).read_text(encoding="utf-8")
        for name in ("cli.zh-TW.html", "webui.zh-TW.html")
    ]

    for page in en_pages:
        assert 'href="supported-models.html' in page
    for page in zh_pages:
        assert 'href="supported-models.zh-TW.html' in page
    for page in (*en_pages, *zh_pages):
        assert "../core/supported-models" not in page

    supported_models = (output_dir / "supported-models.html").read_text(encoding="utf-8")
    assert "<table" in supported_models
    assert re.search(r'<h3\b[^>]*\bid="[^"]+"', supported_models)


def test_javascript_label_escaping_roundtrip() -> None:
    generator = load_generator_module()
    sample = '複製 "value" \\ path\n下一行'
    escaped = generator.escape_javascript_string(sample)
    assert json.loads('"' + escaped + '"') == sample


def test_help_theme_preference_bridge(tmp_path: Path) -> None:
    output_dir = tmp_path / "help"
    result = run_generator(output_dir)
    assert result.returncode == 0, result.stderr

    css = (output_dir / "help.css").read_text(encoding="utf-8")
    assert ':root[data-theme="dark"]' in css
    assert "prefers-color-scheme: dark" in css
    assert ':root[data-theme="system"]' in css

    for name in ("webui.html", "webui.zh-TW.html", "supported-models.html", "supported-models.zh-TW.html"):
        page = (output_dir / name).read_text(encoding="utf-8")
        assert "meters-tool.webui.theme" in page
        assert "URLSearchParams" in page
        # Query theme must be resolved before cookie fallback.
        assert page.index("URLSearchParams") < page.index("document.cookie")
        # Theme query must be resolved before stylesheet.
        assert page.index("meters-tool.webui.theme") < page.index('href="help.css"')
        # Valid query theme must override cookie and propagate to Help HTML links.
        assert 'searchParams.set("theme"' in page or "searchParams.set('theme'" in page
        assert 'a[href]' in page


def test_tracked_webui_help_runtime_bundle_matches_generator(tmp_path: Path) -> None:
    output_dir = tmp_path / "help"
    result = run_generator(output_dir)
    assert result.returncode == 0, result.stderr

    runtime_help_dir = REPO_ROOT / "src" / "meters_tool_webui" / "static" / "help"
    assert runtime_help_dir.is_dir(), f"WebUI runtime Help directory is missing: {runtime_help_dir}"

    webui_runtime_files = [
        "webui.html",
        "webui.zh-TW.html",
        "supported-models.html",
        "supported-models.zh-TW.html",
        "help.css",
    ]
    for name in webui_runtime_files:
        fresh = (output_dir / name).read_bytes()
        tracked = (runtime_help_dir / name).read_bytes()
        assert fresh == tracked, f"tracked WebUI Help asset is stale: {name}"
        # Also guard that no cli artifacts were copied into WebUI static tree
    assert not (runtime_help_dir / "cli.html").exists()
    assert not (runtime_help_dir / "cli.zh-TW.html").exists()


def test_tracked_cli_help_runtime_bundle_matches_generator(tmp_path: Path) -> None:
    output_dir = tmp_path / "help"
    result = run_generator(output_dir)
    assert result.returncode == 0, result.stderr

    runtime_help_dir = REPO_ROOT / "src" / "meters_tool_cli" / "help"
    assert runtime_help_dir.is_dir(), f"CLI runtime Help directory is missing: {runtime_help_dir}"

    cli_runtime_files = [
        "cli.html",
        "cli.zh-TW.html",
        "supported-models.html",
        "supported-models.zh-TW.html",
        "help.css",
    ]
    for name in cli_runtime_files:
        fresh = (output_dir / name).read_bytes()
        tracked = (runtime_help_dir / name).read_bytes()
        assert fresh == tracked, f"tracked CLI Help asset is stale: {name}"
    assert not (runtime_help_dir / "webui.html").exists()
    assert not (runtime_help_dir / "webui.zh-TW.html").exists()


def test_render_markdown_rejects_raw_html_and_unsafe_links() -> None:
    generator = load_generator_module()
    rejected = [
        "<script>alert(1)</script>",
        '<div onclick="alert(1)">hi</div>',
        '<a href="javascript:alert(1)">x</a>',
        '<a id="x" onclick="alert(1)"></a>',
        '<a id="x" id="y"></a>',
        '<a id="x">',
        "</a>",
        '<img src="https://example.com/x.png">',
        "text <br> more",
        "<!-- comment -->",
        "[x](javascript:alert(1))",
        "[x](JaVaScRiPt:alert(1))",
        "[x](&#106;avascript:alert(1))",
        "[x](data:text/html;base64,PHNjcmlwdD4=)",
        "[x](vbscript:msgbox)",
        "[x](file:///etc/passwd)",
        "[x](//example.com/path)",
        "[x](/absolute/path)",
        r"[x](\\example.com\path)",
        "[x][ref]\n\n[ref]: data:text/html,hi",
        "![img](https://example.com/x.png)",
        "[x](mailto:user@example.com)",
        "[x](java%73cript:alert(1))",
        "[x](%6aavascript:alert(1))",
        "[x](javascript%3aalert(1))",
        "[x](%2f%2fexample.com/path)",
        "[x](%5cexample.com)",
    ]
    for source in rejected:
        try:
            generator.render_markdown(source, "test.md")
        except SystemExit:
            continue
        raise AssertionError(f"expected rejection: {source!r}")


def test_render_markdown_allows_anchors_code_examples_and_safe_links() -> None:
    generator = load_generator_module()
    allowed = [
        '<a id="section" name="section"></a>\n\n# Title',
        "<a name='section' id='section'></a>\n\n# Title",
        '<A NAME="section" ID="section"></A>\n\n# Title',
        '<a id="section"></a>\n\n# Title',
        '<a name="section"></a>\n\n# Title',
        "`<script>alert(1)</script>`",
        "```html\n<script>alert(1)</script>\n```",
        "[x](#section) [y](supported-models.html) [z](https://example.com)",
        "[x](http://example.com) [y](../core/supported-models.md)",
        "a < b &copy; c",
    ]
    for source in allowed:
        rendered = generator.render_markdown(source, "test.md")
        assert rendered


def test_render_page_placeholder_text_in_title_and_content_is_literal() -> None:
    generator = load_generator_module()
    template = " ".join(generator.REQUIRED_PLACEHOLDERS)
    rendered = generator.render_page(
        template,
        lang="en",
        title="{{HELP_CONTENT}}",
        chrome=generator.HELP_CHROME["en"],
        content="body {{HELP_TITLE}} text",
    )
    assert "{{HELP_CONTENT}}" in rendered
    assert "body {{HELP_TITLE}} text" in rendered


def test_render_page_rejects_missing_duplicate_and_unknown_placeholders() -> None:
    generator = load_generator_module()
    templates = [
        " ".join(generator.REQUIRED_PLACEHOLDERS[:-1]),
        " ".join(generator.REQUIRED_PLACEHOLDERS) + " {{HELP_TITLE}}",
        " ".join(generator.REQUIRED_PLACEHOLDERS) + " {{HELP_UNKNOWN}}",
        " ".join(generator.REQUIRED_PLACEHOLDERS) + " {{HELP_CONTENT2}}",
        " ".join(generator.REQUIRED_PLACEHOLDERS) + " {{help_content}}",
        " ".join(generator.REQUIRED_PLACEHOLDERS) + " {{ HELP_CONTENT }}",
        " ".join(generator.REQUIRED_PLACEHOLDERS) + " {{HELP-CONTENT}}",
        " ".join(generator.REQUIRED_PLACEHOLDERS) + " {{HELP.CONTENT}}",
        " ".join(generator.REQUIRED_PLACEHOLDERS) + " {{}}",
    ]
    for template in templates:
        try:
            generator.render_page(
                template,
                lang="en",
                title="Title",
                chrome=generator.HELP_CHROME["en"],
                content="body",
            )
        except SystemExit:
            continue
        raise AssertionError(f"expected rejection: {template!r}")


def test_generate_bundle_failure_leaves_output_untouched(tmp_path: Path) -> None:
    generator = load_generator_module()
    repo = tmp_path / "repo"
    (repo / "docs" / "help").mkdir(parents=True)
    (repo / "docs" / "help" / "template.html").write_text(
        " ".join(generator.REQUIRED_PLACEHOLDERS), encoding="utf-8"
    )
    (repo / "docs" / "help" / "help.css").write_text("body {}", encoding="utf-8")
    for source_name, _output_name, _lang in generator.HELP_SOURCES:
        source = repo / source_name
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("# Title\n\nbody\n", encoding="utf-8")
    bad_source = repo / generator.HELP_SOURCES[-1][0]
    bad_source.write_text("# Title\n\n<script>alert(1)</script>\n", encoding="utf-8")
    generator.REPO_ROOT = repo

    output_dir = tmp_path / "out"
    output_dir.mkdir()
    sentinel = output_dir / "cli.html"
    sentinel.write_text("previous good page", encoding="utf-8")
    try:
        generator.generate_help_bundle(output_dir)
    except SystemExit:
        pass
    else:
        raise AssertionError("expected generation to fail")
    assert sentinel.read_text(encoding="utf-8") == "previous good page"
    assert {item.name for item in output_dir.iterdir()} == {"cli.html"}


def test_rewrite_help_links_only_rewrites_anchor_href() -> None:
    generator = load_generator_module()
    rendered = (
        '<p><a href="../core/supported-models.md#models">models</a> '
        '<code>href="../core/supported-models.md"</code></p>'
        "<pre><code>&lt;a href=\"../core/supported-models.zh-TW.md\"&gt;"
        "</code></pre>"
    )
    rewritten = generator.rewrite_help_links(rendered)
    assert '<a href="supported-models.html#models">' in rewritten
    assert '<code>href="../core/supported-models.md"</code>' in rewritten
    assert "../core/supported-models.zh-TW.md" in rewritten


def test_rewrite_help_links_decodes_entity_and_percent_spellings() -> None:
    generator = load_generator_module()
    cases = [
        ("[m](../core/supported-models&#46;md)", "supported-models.html"),
        ("[m](../core/supported-models&#x2e;md)", "supported-models.html"),
        ("[m](../core/supported-models&period;md)", "supported-models.html"),
        ("[m](../core/supported-models%2emd)", "supported-models.html"),
        ("[m](../core/supported-models%2Emd#models)", "supported-models.html#models"),
        ("[m](../core/supported-models.MD)", "supported-models.html"),
        (
            "[m](../core/supported-models.md?x=1&y=2#models)",
            "supported-models.html?x=1&amp;y=2#models",
        ),
        ('[m](../core/supported-models.md "Title")', "supported-models.html"),
        (
            "[m][ref]\n\n[ref]: ../core/supported-models&#46;md \"Title\"",
            "supported-models.html",
        ),
        ("[m](../core/%73upported-models.md)", "supported-models.html"),
        ("[m](..%2fcore%2fsupported-models.md)", "supported-models.html"),
        (
            "[m](../core/supported-models.zh-TW&#46;md)",
            "supported-models.zh-TW.html",
        ),
        (
            "[m](../core/supported-models.zh-tw.md)",
            "supported-models.zh-TW.html",
        ),
        # Dot segments and repeated slashes normalize to the same
        # destination and rewrite identically.
        ("[m](../core/./supported-models.md)", "supported-models.html"),
        ("[m](./../core/supported-models.md)", "supported-models.html"),
        ("[m](../cli/../core/supported-models.md)", "supported-models.html"),
        ("[m](../core//supported-models.md)", "supported-models.html"),
        ("[m](.//../core///./supported-models.md)", "supported-models.html"),
        (
            "[m](../webui/../core/./supported-models.zh-TW.md#型號)",
            "supported-models.zh-TW.html#型號",
        ),
        (
            "[m](../core/./supported-models.MD?x=1#models)",
            "supported-models.html?x=1#models",
        ),
        (
            '[m](../core/./supported-models.md "Title")',
            "supported-models.html",
        ),
        (
            "[m][ref]\n\n[ref]: ./../core//supported-models.md \"Title\"",
            "supported-models.html",
        ),
        # Encoded dot segments combine with normalization.
        ("[m](%2e%2e/core/supported-models.md)", "supported-models.html"),
        ("[m](../core/%2e/supported-models.md)", "supported-models.html"),
        ("[m](&#46;&#46;/core/supported-models.md)", "supported-models.html"),
        (
            "[m](../core/./supported-models&#46;md)",
            "supported-models.html",
        ),
    ]
    for source, expected_href in cases:
        rewritten = generator.rewrite_help_links(
            generator.render_markdown(source, "test.md")
        )
        assert f'href="{expected_href}"' in rewritten, source
        assert "supported-models.md" not in rewritten, source
    # Code examples keep every spelling exactly as written.
    for source in (
        "`[m](../core/supported-models&#46;md)`",
        "```\n[m](../core/supported-models&#46;md)\n```",
        "`[m](../core/./supported-models.md)`",
        "```\n[m](../core//supported-models.md)\n```",
    ):
        rewritten = generator.rewrite_help_links(
            generator.render_markdown(source, "test.md")
        )
        assert "supported-models.html" not in rewritten, source


def test_rewrite_help_links_normalization_never_escapes_bundle() -> None:
    generator = load_generator_module()
    # Destinations that normalize somewhere other than the two
    # bundled documents are left exactly as written; normalization
    # must not pull an escaping path into the bundle.
    for source in (
        "[m](../../core/supported-models.md)",
        "[m](../core/../../core/supported-models.md)",
        "[m](core/supported-models.md)",
        "[m](./core/supported-models.md)",
        "[m](../supported-models.md)",
        "[m](../core/../supported-models.md)",
        "[m](supported-models.md)",
    ):
        rewritten = generator.rewrite_help_links(
            generator.render_markdown(source, "test.md")
        )
        assert "supported-models.html" not in rewritten, source
        assert "supported-models.md" in rewritten, source
    # Dangerous destinations stay rejected with dot segments or
    # encoding mixed in.
    for source in (
        "[x](./%5cexample.com)",
        "[x](/./absolute/path)",
        "[x](javascript%3aalert(1))",
        "[x](%2f%2fexample.com/path)",
    ):
        try:
            generator.render_markdown(source, "test.md")
        except SystemExit:
            continue
        raise AssertionError(f"expected rejection: {source!r}")
