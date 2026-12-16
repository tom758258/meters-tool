"""Protect CI responsibilities and conservative Windows change detection."""

from __future__ import annotations

from fnmatch import fnmatchcase
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "tests.yml"


def change_filters(workflow: str) -> dict[str, list[str]]:
    match = re.search(r"(?m)^\s{10}filters: \|\n((?:\s{12,}.*\n)+)", workflow)
    assert match, "Change detection filters missing"
    filters: dict[str, list[str]] = {}
    group = ""
    for raw_line in match.group(1).splitlines():
        line = raw_line.strip()
        if line.endswith(":"):
            group = line[:-1]
            filters[group] = []
        elif line.startswith("- '") and line.endswith("'"):
            filters[group].append(line[3:-1])
    return filters


def affected(filters: dict[str, list[str]], path: str, category: str) -> bool:
    return any(fnmatchcase(path, pattern) for pattern in filters[category])


def test_ci_separates_windows_validation_and_real_packaging_from_release_acceptance():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    for job in (
        "quality-webui:",
        "pytest-linux:",
        "pytest-windows:",
        "detect-validation-changes:",
        "windows-validation:",
        "packaging-validation:",
        "release-acceptance-validation:",
        "windows-packaging-smoke:",
    ):
        assert f"  {job}" in workflow
    assert "needs: detect-validation-changes" in workflow
    # Each conditional Windows job is gated by its own responsibility
    # filter, so a release-tooling change cannot trigger the wrapper or
    # validation-helper jobs that never test it (and vice versa).
    assert "steps.filter.outputs.windows_validation" in workflow
    assert "steps.filter.outputs.packaging_validation" in workflow
    assert "steps.filter.outputs.release_validation" in workflow
    assert "steps.filter.outputs.packaging" in workflow
    assert "steps.filter.outputs.release_layout" in workflow
    assert "outputs.windows_validation == 'true'" in workflow
    assert "outputs.packaging_validation == 'true'" in workflow
    assert "outputs.release_validation == 'true'" in workflow
    assert "scripts\\release-acceptance.ps1" not in workflow
    assert r".\scripts\build_desktop.ps1" in workflow
    assert r".\scripts\build_release.ps1" in workflow
    assert "tests/packaging/test_release_acceptance.py" in workflow
    assert "tests/packaging/test_release_artifacts.py" in workflow
    # The release tooling job stays focused on both PR and main push; the
    # complete no-hardware suite belongs to formal acceptance only.
    release_job = workflow.split("  release-acceptance-validation:", 1)[1].split(
        "  windows-packaging-smoke:", 1
    )[0]
    assert 'pytest tests' not in release_job
    assert 'not hardware' not in release_job
    assert "github.event_name" not in release_job
    assert '-m "not hardware and windows_powershell"' in workflow
    assert "-m frontend_node" in workflow


def test_path_filters_cover_safety_changes_without_building_for_simple_docs():
    filters = change_filters(WORKFLOW.read_text(encoding="utf-8"))
    categories = (
        "windows_validation",
        "packaging_validation",
        "release_validation",
        "packaging",
        "release_layout",
    )
    assert tuple(filters) == categories
    # Flags are (windows_validation, packaging_validation,
    # release_validation, packaging, release_layout). Each file triggers
    # only the conditional jobs that actually test or build with it;
    # packaging/release_layout together gate the real Windows packaging
    # smoke, in desktop mode or full release-layout mode respectively.
    expected = {
        "README.md": (False, False, False, False, False),
        "src/meters_tool_core/acquisition.py": (True, True, False, True, False),
        "src/meters_tool_cli/_parser.py": (True, True, False, True, False),
        "src/meters_tool_cli/help/cli.html": (False, False, False, True, False),
        "src/meters_tool_webui/server.py": (False, False, False, True, False),
        "src/meters_tool_cli/cli.py": (True, True, False, True, False),
        "src/meters_tool_webui/static/app.js": (False, False, False, True, False),
        "desktop/main.cjs": (False, False, False, True, False),
        "desktop/package.json": (False, False, False, True, True),
        "desktop/package-lock.json": (False, False, False, True, True),
        "scripts/_artifact_privacy.ps1": (True, True, False, False, False),
        "scripts/_frequency_period_scpi_probe.py": (True, False, False, False, False),
        "scripts/_validation_helpers.ps1": (True, True, False, False, False),
        "scripts/live-cli-check.ps1": (True, False, False, False, False),
        "scripts/preflight-cli.ps1": (True, False, False, False, False),
        "scripts/check_text_hygiene.py": (False, False, False, False, False),
        # Thin entry points: the acceptance entry is exercised by the
        # wrapper job and the release-tooling contracts; the ordinary
        # build entries are exercised by the real packaging smoke, and
        # the release entry additionally by the release-tooling contracts.
        "scripts/release-acceptance.ps1": (True, False, True, False, False),
        "scripts/build_windows_bundle.ps1": (False, False, False, True, False),
        "scripts/build_desktop.ps1": (False, False, False, True, False),
        "scripts/build_release.ps1": (False, False, True, True, True),
        # Migrated Python release tooling: focused release contracts plus
        # the real Windows build. desktop_bundle_smoke is imported by the
        # build entry but only executed during acceptance, so it uses the
        # desktop-mode smoke rather than the full release-layout build.
        "scripts/release_tool.py": (False, False, True, True, True),
        "scripts/release_builders.py": (False, False, True, True, True),
        "scripts/release_artifacts.py": (False, False, True, True, True),
        "scripts/desktop_bundle_smoke.py": (False, False, True, True, False),
        "scripts/meters-tool-windows.spec": (False, False, False, True, False),
        "tests/cli/test_cli_wrappers.py": (True, False, False, False, False),
        "tests/cli/test_live_artifact_privacy.py": (True, False, False, False, False),
        "tests/packaging/test_validation_helpers.py": (False, True, False, False, False),
        "tests/packaging/test_release_acceptance.py": (False, False, True, False, False),
        "tests/packaging/test_release_artifacts.py": (False, False, True, False, False),
        "docs/help/README.md": (False, False, False, True, False),
        "pyproject.toml": (True, True, True, True, True),
        "uv.lock": (True, True, True, True, False),
        ".github/workflows/tests.yml": (True, True, True, True, False),
        ".github/workflows/build-windows.yml": (False, False, True, True, True),
    }
    for path, flags in expected.items():
        actual = tuple(affected(filters, path, category) for category in categories)
        assert actual == flags, (path, actual, flags)
