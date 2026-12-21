from __future__ import annotations

import argparse
import html
from html.parser import HTMLParser
import json
import re
import shutil
from pathlib import Path
from urllib.parse import unquote

import markdown
from markdown.extensions.toc import TocExtension, slugify_unicode


REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_RELATIVE_PATH = "docs/help/template.html"
STYLESHEET_RELATIVE_PATH = "docs/help/help.css"

HELP_SOURCES = (
    ("docs/cli/USER_GUIDE.md", "cli.html", "en"),
    ("docs/cli/USER_GUIDE.zh-TW.md", "cli.zh-TW.html", "zh-TW"),
    ("docs/webui/USER_GUIDE.md", "webui.html", "en"),
    ("docs/webui/USER_GUIDE.zh-TW.md", "webui.zh-TW.html", "zh-TW"),
    ("docs/core/supported-models.md", "supported-models.html", "en"),
    ("docs/core/supported-models.zh-TW.md", "supported-models.zh-TW.html", "zh-TW"),
)

HELP_CHROME = {
    "en": {
        "toc_label": "Contents",
        "copy_label": "Copy",
        "copied_label": "Copied",
    },
    "zh-TW": {
        "toc_label": "章節導覽",
        "copy_label": "複製",
        "copied_label": "已複製",
    },
}

REQUIRED_PLACEHOLDERS = (
    "{{HELP_LANG}}",
    "{{HELP_TITLE}}",
    "{{HELP_TOC_LABEL}}",
    "{{HELP_COPY_LABEL}}",
    "{{HELP_COPIED_LABEL}}",
    "{{HELP_CONTENT}}",
)

_PLACEHOLDER_RE = re.compile(r"\{\{[^{}]*\}\}")

# Raw HTML in a Help source is rejected (fail closed) except an explicit
# anchor carrying only id and/or name attributes, in either order and with
# any HTML quote style. The Traditional Chinese WebUI guide uses anchors
# with both id and name set to the same value. Python-Markdown stashes raw
# HTML separately from the tags it generates, so code spans and fenced code
# examples are not mistaken for raw HTML; its generated fenced-code blocks
# and character references also pass through that stash and are allowed.
_ANCHOR_ATTRIBUTE = (
    r"(?:id|name)\s*=\s*"
    r"(?:\"[^\s\"'<>=`/]+\"|'[^\s\"'<>=`/]+'|[^\s\"'<>=`/]+)"
)
_ANCHOR_OPEN_RE = re.compile(
    rf"<a(?:\s+{_ANCHOR_ATTRIBUTE}){{1,2}}\s*/?>",
    re.IGNORECASE,
)
_ANCHOR_CLOSE_RE = re.compile(r"</a\s*>", re.IGNORECASE)
_FENCED_CODE_RE = re.compile(
    r'<pre><code(?: class="language-[^"<]*")?>[^<]*</code></pre>\n?',
    re.DOTALL,
)
_ENTITY_RE = re.compile(r"&(?:#\d+|#[xX][0-9a-fA-F]+|[a-zA-Z][a-zA-Z0-9]+);")
_SCHEME_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*):")
_ALLOWED_LINK_SCHEMES = {"http", "https"}


def escape_html_attribute(value: str) -> str:
    return html.escape(value, quote=True)


def escape_html_text(value: str) -> str:
    return html.escape(value, quote=False)


def escape_javascript_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)[1:-1]


def fail(message: str) -> None:
    raise SystemExit(f"Error: {message}")


def _validate_template_placeholders(template: str) -> None:
    found = _PLACEHOLDER_RE.findall(template)
    for placeholder in REQUIRED_PLACEHOLDERS:
        if found.count(placeholder) != 1:
            fail(f"Help template must contain {placeholder} exactly once.")
    unknown = sorted(set(found) - set(REQUIRED_PLACEHOLDERS))
    if unknown:
        fail(f"Help template contains unknown placeholder: {unknown[0]}")


def load_help_template() -> str:
    template_path = REPO_ROOT / TEMPLATE_RELATIVE_PATH
    if not template_path.is_file():
        fail(f"Help template not found: {TEMPLATE_RELATIVE_PATH}")
    template = template_path.read_text(encoding="utf-8")
    _validate_template_placeholders(template)
    return template


def extract_document_title(markdown_text: str, source_name: str) -> str:
    match = re.search(r"^#\s+(.+?)\s*$", markdown_text, re.MULTILINE)
    if match is None:
        fail(f"Help source has no level-1 heading: {source_name}")
    return match.group(1).strip()


def _validate_raw_html(raw_blocks: list[str], source_name: str) -> None:
    anchor_opens = 0
    anchor_closes = 0
    for raw in raw_blocks:
        if _ENTITY_RE.fullmatch(raw) or _FENCED_CODE_RE.fullmatch(raw):
            continue
        if _ANCHOR_OPEN_RE.fullmatch(raw.strip()):
            attribute_names = re.findall(
                r"\b(id|name)\s*=", raw, flags=re.IGNORECASE
            )
            if len(attribute_names) != len(
                {name.lower() for name in attribute_names}
            ):
                fail(
                    f"Unsupported raw HTML in Help source {source_name}: "
                    f"{raw.strip()[:80]}"
                )
            anchor_opens += 1
            if raw.strip().endswith("/>"):
                anchor_closes += 1
            continue
        if _ANCHOR_CLOSE_RE.fullmatch(raw.strip()):
            anchor_closes += 1
            continue
        fail(
            f"Unsupported raw HTML in Help source {source_name}: "
            f"{raw.strip()[:80]} "
            '(only explicit <a id="..."> anchors are allowed)'
        )
    if anchor_opens != anchor_closes:
        fail(f"Unbalanced explicit anchor in Help source {source_name}")


def _validate_link_destination(destination: str, source_name: str) -> None:
    # Validate the destination a browser would navigate to: character
    # references are already decoded by the HTML parser, and any remaining
    # whitespace or control character makes the destination ambiguous.
    if any(ord(character) <= 0x20 or ord(character) == 0x7F for character in destination):
        fail(f"Unsupported Help link in {source_name}: {destination}")
    if "\\" in destination:
        fail(f"Unsupported Help link in {source_name}: {destination}")
    if destination.startswith("#"):
        return
    if destination.startswith("/"):
        # Absolute and protocol-relative destinations leave the offline
        # bundle; bundled pages link with relative paths or fragments.
        fail(f"Unsupported Help link in {source_name}: {destination}")
    scheme_match = _SCHEME_RE.match(destination)
    if scheme_match is not None:
        if scheme_match.group(1).lower() not in _ALLOWED_LINK_SCHEMES:
            fail(f"Unsupported Help link in {source_name}: {destination}")
        return
    # Percent-decoding must not smuggle a destination past the checks
    # above: an encoded scheme, backslash, control character, or
    # leading slash is rejected on its decoded form as well.
    decoded = unquote(destination)
    if decoded != destination:
        if any(ord(character) < 0x20 or ord(character) == 0x7F for character in decoded):
            fail(f"Unsupported Help link in {source_name}: {destination}")
        if "\\" in decoded or decoded.startswith("/"):
            fail(f"Unsupported Help link in {source_name}: {destination}")
        decoded_scheme = _SCHEME_RE.match(decoded)
        if (
            decoded_scheme is not None
            and decoded_scheme.group(1).lower() not in _ALLOWED_LINK_SCHEMES
        ):
            fail(f"Unsupported Help link in {source_name}: {destination}")
    # A plain relative path stays inside the bundle or repository docs.


class _RenderedContentValidator(HTMLParser):
    """Validate link destinations in rendered Help content.

    Parsing the rendered HTML (instead of matching source text) means code
    examples mentioning href="..." are not mistaken for links, while
    Markdown links, reference links, and autolinks are all checked at
    their actual destination.
    """

    def __init__(self, source_name: str) -> None:
        super().__init__(convert_charrefs=True)
        self._source_name = source_name

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "img":
            fail(
                f"Unsupported image in Help source {self._source_name}: "
                "the offline Help bundle contains no image resources"
            )
        for name, value in attrs:
            if name in {"href", "src", "action", "formaction"} and value:
                _validate_link_destination(value, self._source_name)


def render_markdown(markdown_text: str, source_name: str = "Help source") -> str:
    converter = markdown.Markdown(
        extensions=[
            "fenced_code",
            "tables",
            "sane_lists",
            TocExtension(slugify=slugify_unicode),
        ]
    )
    rendered = converter.convert(markdown_text)
    _validate_raw_html(converter.htmlStash.rawHtmlBlocks, source_name)
    validator = _RenderedContentValidator(source_name)
    validator.feed(rendered)
    validator.close()
    return rendered


class _HelpLinkRewriter(HTMLParser):
    """Locate anchor href attributes for link rewriting.

    Only actual <a> start tags are considered, so the same text
    inside code spans or fenced examples (escaped text, not tags)
    is preserved exactly. Replacements are spliced into the original
    HTML by offset, leaving every other byte unchanged.
    """

    def __init__(self, rendered_html: str) -> None:
        super().__init__(convert_charrefs=False)
        self._html = rendered_html
        self._line_starts = [0]
        for match in re.finditer("\n", rendered_html):
            self._line_starts.append(match.end())
        self.replacements: list[tuple[int, int, str]] = []

    def _offset(self) -> int:
        line, column = self.getpos()
        return self._line_starts[line - 1] + column

    @staticmethod
    def _rewritten_href(value: str) -> str | None:
        # The parser hands us the entity-decoded destination; percent
        # decoding and case folding then recognize every spelling of
        # the two bundled documents (&#46;, %2e, .MD, zh-tw, ...).
        # The query/fragment suffix is preserved, and the result is
        # normalized to the canonical bundled page name.
        suffix_at = len(value)
        for separator in ("?", "#"):
            at = value.find(separator)
            if at >= 0:
                suffix_at = min(suffix_at, at)
        path, suffix = value[:suffix_at], value[suffix_at:]
        decoded_path = unquote(path).casefold()
        # Lexically normalize dot segments and repeated slashes so
        # every spelling of the same relative destination rewrites
        # the same way (../core/./x, ./../core/x, ../cli/../core/x,
        # ../core//x). A ".." that cannot cancel a preceding segment
        # is kept, so a destination that escapes further than the
        # bundled documents (../../core/x) never matches.
        segments: list[str] = []
        for segment in decoded_path.split("/"):
            if segment in ("", "."):
                continue
            if segment == ".." and segments and segments[-1] != "..":
                segments.pop()
                continue
            segments.append(segment)
        normalized_path = "/".join(segments)
        for source, target in (
            ("../core/supported-models.zh-tw.md", "supported-models.zh-TW.html"),
            ("../core/supported-models.md", "supported-models.html"),
        ):
            if normalized_path == source:
                return target + suffix
        return None

    @staticmethod
    def _href_value_span(tag_text: str) -> tuple[int, int, str] | None:
        """Span and quote style of the first href value in a start tag.

        The raw value may spell the destination with character
        references, so it cannot be located by searching for the
        decoded value; scan the attribute list instead. The first
        href wins, matching browser behavior for duplicate attributes.
        """
        position = 1
        while position < len(tag_text) and not tag_text[position].isspace():
            if tag_text[position] in "/>":
                return None
            position += 1
        while position < len(tag_text):
            while position < len(tag_text) and tag_text[position].isspace():
                position += 1
            if position >= len(tag_text) or tag_text[position] in "/>":
                return None
            name_start = position
            while position < len(tag_text) and not tag_text[position].isspace() and tag_text[position] not in "=/>":
                position += 1
            name = tag_text[name_start:position].lower()
            while position < len(tag_text) and tag_text[position].isspace():
                position += 1
            if position >= len(tag_text) or tag_text[position] != "=":
                continue
            position += 1
            while position < len(tag_text) and tag_text[position].isspace():
                position += 1
            if position < len(tag_text) and tag_text[position] in "\"'":
                quote = tag_text[position]
                value_start = position + 1
                value_end = tag_text.find(quote, value_start)
                if value_end < 0:
                    return None
                if name == "href":
                    return value_start, value_end, quote
                position = value_end + 1
            else:
                value_start = position
                while position < len(tag_text) and not tag_text[position].isspace() and tag_text[position] != ">":
                    position += 1
                if name == "href":
                    return value_start, position, ""
        return None

    def _check_anchor(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        for name, value in attrs:
            if name != "href":
                continue
            if not value:
                return
            rewritten = self._rewritten_href(value)
            if rewritten is None:
                return
            tag_text = self.get_starttag_text() or ""
            span = self._href_value_span(tag_text)
            if span is None:
                return
            value_start, value_end, quote = span
            replacement = escape_html_attribute(rewritten)
            if not quote and any(character.isspace() for character in replacement):
                replacement = f'"{replacement}"'
            start = self._offset()
            self.replacements.append(
                (start + value_start, start + value_end, replacement)
            )
            return

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._check_anchor(tag, attrs)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._check_anchor(tag, attrs)


def rewrite_help_links(rendered_html: str) -> str:
    rewriter = _HelpLinkRewriter(rendered_html)
    rewriter.feed(rendered_html)
    rewriter.close()
    for start, end, target in reversed(rewriter.replacements):
        rendered_html = rendered_html[:start] + target + rendered_html[end:]
    return rendered_html


def render_page(
    template: str,
    *,
    lang: str,
    title: str,
    chrome: dict[str, str],
    content: str,
) -> str:
    _validate_template_placeholders(template)
    values = {
        "{{HELP_LANG}}": escape_html_attribute(lang),
        "{{HELP_TITLE}}": escape_html_text(title),
        "{{HELP_TOC_LABEL}}": escape_html_text(chrome["toc_label"]),
        "{{HELP_COPY_LABEL}}": escape_javascript_string(chrome["copy_label"]),
        "{{HELP_COPIED_LABEL}}": escape_javascript_string(chrome["copied_label"]),
        "{{HELP_CONTENT}}": content,
    }
    # Single-pass substitution: placeholder-shaped text inside the title
    # or content is literal document text and must not be replaced or
    # mistaken for an unresolved template placeholder.
    return _PLACEHOLDER_RE.sub(lambda match: values[match.group(0)], template)


def generate_help_bundle(output_dir: Path) -> None:
    template = load_help_template()
    stylesheet_path = REPO_ROOT / STYLESHEET_RELATIVE_PATH
    if not stylesheet_path.is_file():
        fail(f"Help stylesheet not found: {STYLESHEET_RELATIVE_PATH}")

    # Render and validate every page before writing anything, so a
    # rejected source cannot leave a partial or non-compliant bundle in
    # the output directory.
    pages: dict[str, str] = {}
    for source_name, output_name, lang in HELP_SOURCES:
        source_path = REPO_ROOT / source_name
        if not source_path.is_file():
            fail(f"Help source not found: {source_name}")
        markdown_text = source_path.read_text(encoding="utf-8")
        title = extract_document_title(markdown_text, source_name)
        content = rewrite_help_links(render_markdown(markdown_text, source_name))
        pages[output_name] = render_page(
            template, lang=lang, title=title, chrome=HELP_CHROME[lang], content=content
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(stylesheet_path, output_dir / "help.css")
    for output_name, page in pages.items():
        (output_dir / output_name).write_text(page, encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Generate the offline Help bundle from canonical Markdown sources."
    )
    parser.add_argument(
        "--output-dir",
        required=True,
        help="Directory that receives the flat generated Help bundle.",
    )
    arguments = parser.parse_args(argv)
    generate_help_bundle(Path(arguments.output_dir))


if __name__ == "__main__":
    main()
