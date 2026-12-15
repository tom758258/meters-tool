from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]
RELEASE_ACCEPTANCE = REPO_ROOT / "scripts" / "release-acceptance.ps1"
BUILD_RELEASE = REPO_ROOT / "scripts" / "build_release.ps1"
BUILD_DESKTOP = REPO_ROOT / "scripts" / "build_desktop.ps1"
BUILD_DESKTOP_BACKEND = REPO_ROOT / "scripts" / "build_desktop_backend.ps1"
BUILD_WINDOWS_BUNDLE = REPO_ROOT / "scripts" / "build_windows_bundle.ps1"
WINDOWS_SPEC = REPO_ROOT / "scripts" / "meters-tool-windows.spec"
DESKTOP_MAIN = REPO_ROOT / "desktop" / "main.cjs"
DESKTOP_PACKAGE = REPO_ROOT / "desktop" / "package.json"
TESTS_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "tests.yml"
OLD_CLI_BUILDER = REPO_ROOT / "scripts" / "build_cli_exe.ps1"
OLD_WEBUI_BUILDER = REPO_ROOT / "scripts" / "build_webui_exe.ps1"
OLD_RELEASE_CHECK = REPO_ROOT / "scripts" / "release-cli-check.ps1"


sys.path.insert(0, str(REPO_ROOT / "scripts"))
import release_tool as tool  # noqa: E402
from release_artifacts import REQUIRED_EXES, release_names, verify_assets  # noqa: E402


def git_at(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def source_repo(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    monkeypatch.setattr(tool, "ROOT", root)
    monkeypatch.setattr(tool, "TMP", root / ".tmp_tests")
    monkeypatch.setattr(tool, "windows", lambda: None)
    (root / "pyproject.toml").write_text(
        '[project]\nname = "meters-tool"\nversion = "4.0.0"\nrequires-python = ">=3.10"\n'
        '[project.scripts]\nmeters-tool = "meters_tool_cli.cli:main"\n',
        encoding="utf-8",
    )
    (root / "desktop").mkdir()
    (root / "desktop/package.json").write_text('{"version":"4.0.0"}', encoding="utf-8")
    (root / "desktop/package-lock.json").write_text(
        '{"version":"4.0.0","packages":{"":{"version":"4.0.0"}}}', encoding="utf-8",
    )
    (root / ".gitignore").write_text(".tmp_tests/\n", encoding="utf-8")
    (root / "marker.txt").write_text("original", encoding="utf-8")
    git_at(root, "init")
    git_at(root, "config", "user.email", "fixture@example.invalid")
    git_at(root, "config", "user.name", "Fixture")
    git_at(root, "add", ".")
    git_at(root, "commit", "-m", "Fixture")
    return root


def fake_distribution_build(destination):
    _, wheel, sdist, _ = release_names("4.0.0")
    metadata = b"Name: meters-tool\nVersion: 4.0.0\nRequires-Python: >=3.10\n\n"
    with zipfile.ZipFile(destination / wheel, "w") as archive:
        archive.writestr("meters_tool-4.0.0.dist-info/METADATA", metadata)
        archive.writestr("meters_tool-4.0.0.dist-info/entry_points.txt",
                         "[console_scripts]\nmeters-tool = meters_tool_cli.cli:main\n")
        for package in ("meters_tool_core", "meters_tool_cli", "meters_tool_webui"):
            archive.writestr(f"{package}/__init__.py", "")
    with tarfile.open(destination / sdist, "w:gz") as archive:
        member = tarfile.TarInfo("meters_tool-4.0.0/PKG-INFO")
        member.size = len(metadata)
        archive.addfile(member, io.BytesIO(metadata))


def test_build_uses_one_snapshot_and_never_overwrites(source_repo):
    root = source_repo
    calls = []

    def invoke(name, *args):
        if name == "build_distributions":
            source, destination = args[3], args[5]
            assert source != root
            assert (source / "marker.txt").read_text() == "original"
            calls.append(source)
            fake_distribution_build(destination)
            # The Desktop builder must use the same snapshot, not the working tree.
            (root / "marker.txt").write_text("changed", encoding="utf-8")
        elif name == "build_desktop":
            source = args[-1]
            assert source == calls[0]
            assert (source / "marker.txt").read_text() == "original"
            calls.append(source)
            bundle = source / "dist/desktop/win-unpacked"
            (bundle / "_internal").mkdir(parents=True)
            (bundle / "resources").mkdir()
            for exe in REQUIRED_EXES:
                (bundle / exe).write_bytes(b"fixture")
        else:
            pytest.fail(f"Unexpected command: {name}")

    directory = tool.build(root / ".tmp_tests/release", invoke=invoke)
    assert len(calls) == 2
    assert len(verify_assets(directory, "4.0.0")) == 4
    with pytest.raises(FileExistsError):
        tool.build(root / ".tmp_tests/release", invoke=invoke)
    assert len(calls) == 2


def test_source_version_and_output_guards(source_repo):
    root = source_repo
    assert tool.clean_head()
    assert tool.version_of() == "4.0.0"
    with pytest.raises(RuntimeError):
        tool.version_of(requested="9.0.0")
    (root / "desktop/package-lock.json").write_text(
        '{"version":"3.0.0","packages":{"":{"version":"3.0.0"}}}', encoding="utf-8",
    )
    with pytest.raises(RuntimeError):
        tool.version_of()
    with pytest.raises(RuntimeError):
        tool.clean_head()
    with pytest.raises(RuntimeError):
        tool.output_path(root / ".." / "outside")
    with pytest.raises(RuntimeError):
        tool.new_run(root / "outside-tmp", "keysight-34461a")


@pytest.mark.parametrize("fail_install", [False, True])
def test_acceptance_report_and_staging(source_repo, monkeypatch, fail_install):
    root = source_repo
    calls = []

    class FakeRunner:
        def __init__(self, logs=None):
            self.commands = []
            self.env = {}

        def __call__(self, name, *args, **kwargs):
            calls.append(name)
            self.commands.append({"name": name, "exit_code": 0, "success": True})
            if name == "live_cli_plan_only":
                assert "-PlanOnly" in args and "-SkipPreflight" in args
            return ""

    def fake_build(release_root, version, invoke):
        calls.append("build")
        directory = release_root / version
        directory.mkdir(parents=True)
        fake_distribution_build(directory)
        bundle = root / ".tmp_tests/built"
        (bundle / "_internal").mkdir(parents=True)
        (bundle / "resources").mkdir()
        for exe in REQUIRED_EXES:
            (bundle / exe).write_bytes(b"fixture")
        tool.create_windows_zip(bundle, directory / release_names(version)[0], version)
        tool.write_checksums(directory, version)
        return directory

    def select(commit, mode, cache, run_tests, **kwargs):
        from release_test_evidence import select_evidence
        return select_evidence(commit, mode, cache, run_tests,
                               actions=False, fingerprint=lambda: "fixture")

    def install(artifact, work, version, requirements, invoke):
        if fail_install:
            raise RuntimeError("fixture failed")
        calls.append(work.name)

    monkeypatch.setattr(tool, "resolve_target", lambda target, resource: (
        target, "34461A", "SIM::34461A",
    ))
    monkeypatch.setattr(tool, "Runner", FakeRunner)
    monkeypatch.setattr(tool, "build", fake_build)
    monkeypatch.setattr(tool, "select_evidence", select)
    monkeypatch.setattr(tool, "installed_smoke", install)
    monkeypatch.setattr(tool, "smoke", lambda *args: calls.append("smoke"))
    output = root / ".tmp_tests/acceptance"
    if fail_install:
        with pytest.raises(RuntimeError):
            tool.acceptance(output, "keysight-34461a", None, None, "Full")
    else:
        tool.acceptance(output, "keysight-34461a", None, None, "Full")
    report_path, = output.glob("*/*/report.json")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert calls.count("build") == 1
    assert calls.count("pytest_no_hardware") == 1
    assert report["schema_version"] == 1
    commit = tool.clean_head()
    destination = root / ".tmp_tests/staged"
    if fail_install:
        assert report["status"] == "failed"
        assert report["failed_step"] == "wheel-install"
        assert report["steps"][-1]["status"] == "NOT RUN"
        with pytest.raises(RuntimeError):
            tool.stage(output, destination, "4.0.0", commit)
    else:
        assert report["status"] == "passed"
        assert calls.count("preflight_cli") == calls.count("live_cli_plan_only") == 1
        assert all(step["status"] == "PASS" for step in report["steps"])
        tool.stage(output, destination, "4.0.0", commit)
        tool.verify_accepted(destination, report_path, "4.0.0", commit)
        with pytest.raises(RuntimeError):
            tool.verify_accepted(destination, report_path, "4.0.0", "b" * 40)
        (destination / release_names("4.0.0")[0]).write_bytes(b"replacement")
        (destination / "checksums.txt").unlink()
        tool.write_checksums(destination, "4.0.0")
        with pytest.raises(ValueError):
            tool.verify_accepted(destination, report_path, "4.0.0", commit)


@pytest.mark.windows_powershell
@pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell required")
def test_powershell_entry_rejects_non_simulator():
    assert shutil.which("powershell.exe")
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", str(RELEASE_ACCEPTANCE), "-TestMode", "Full", "-Resource", "USB::FAKE"],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode != 0
    assert "matching simulator resource" in result.stdout + result.stderr


def test_windows_bundle_builder_and_spec_define_shared_onedir_contract():
    builder = BUILD_WINDOWS_BUNDLE.read_text(encoding="utf-8-sig")
    spec = WINDOWS_SPEC.read_text(encoding="utf-8-sig")

    assert BUILD_WINDOWS_BUNDLE.exists()
    assert WINDOWS_SPEC.exists()
    assert not OLD_CLI_BUILDER.exists()
    assert not OLD_WEBUI_BUILDER.exists()

    for contract in (
        "[string]$SourceRoot",
        "$sourceRootFull = $repoFull",
        "SourceRoot directory not found",
        "SourceRoot must stay under the repository",
        "DistPath must stay under the repository",
        "WorkRoot must stay under the repository",
        "meters-tool-windows.spec",
        "--source-root $sourceRootFull",
        '$sourcePath = Join-Path $sourceRootFull "src"',
        "$env:PYTHONPATH = $sourcePath",
        "$env:PYTHONPATH = $previousPythonPath",
    ):
        assert contract in builder

    assert spec.count("Analysis(") == 3
    assert spec.count("PYZ(") == 3
    assert spec.count("EXE(") == 3
    assert spec.count("COLLECT(") == 1
    assert "MERGE(" not in spec
    assert 'name="meters-tool"' in spec
    assert 'name="meters-tool-webui-launcher"' in spec
    assert 'name="meters-tool-webui-host"' in spec
    assert 'source_path / "meters_tool_webui" / "_desktop_host.py"' in spec
    assert "console=True" in spec
    assert "console=False" in spec
    assert spec.count('contents_directory="_internal"') == 3
    assert 'application_icon = source_root / "desktop" / "assets" / "meters-icon.ico"' in spec
    assert spec.count("icon=str(application_icon)") == 2
    cli_exe = spec[spec.index("cli_exe = EXE(") : spec.index("launcher_analysis = Analysis(")]
    launcher_exe = spec[
        spec.index("launcher_exe = EXE(") : spec.index("host_analysis = Analysis(")
    ]
    host_exe = spec[spec.index("host_exe = EXE(") : spec.index("bundle = COLLECT(")]
    assert "icon=str(application_icon)" in cli_exe
    assert "icon=str(application_icon)" in launcher_exe
    assert "icon=" not in host_exe
    launcher_analysis = spec[
        spec.index("launcher_analysis = Analysis(") : spec.index("launcher_pyz = PYZ(")
    ]
    host_analysis = spec[
        spec.index("host_analysis = Analysis(") : spec.index("host_pyz = PYZ(")
    ]
    assert '(str(application_icon), "meters_tool_webui/assets")' in launcher_analysis
    assert "str(application_icon)" not in host_analysis
    assert '"meters_tool_webui/static"' in spec
    assert '"_internal/meters_tool_webui/static"' not in spec

    cli_analysis = spec[spec.index("cli_analysis = Analysis(") : spec.index("cli_pyz = PYZ(")]
    assert 'source_path / "meters_tool_cli" / "help"' in cli_analysis
    assert '"meters_tool_cli/help"' in cli_analysis
    assert '"meters_tool_cli/help"' not in launcher_analysis
    assert '"meters_tool_cli/help"' not in host_analysis

    collect = spec[spec.index("bundle = COLLECT(") :]
    for entry in (
        "cli_exe",
        "launcher_exe",
        "host_exe",
        "cli_analysis.datas",
        "cli_analysis.binaries",
        "host_analysis.binaries",
        "host_analysis.datas",
    ):
        assert entry in collect


def test_desktop_build_assembles_shared_onedir_into_electron_directory():
    script = BUILD_DESKTOP.read_text(encoding="utf-8-sig")
    main = DESKTOP_MAIN.read_text(encoding="utf-8-sig")
    package = DESKTOP_PACKAGE.read_text(encoding="utf-8-sig")

    assert "[string]$SourceRoot" in script
    assert not BUILD_DESKTOP_BACKEND.exists()
    assert "build_windows_bundle.ps1" in script
    assert "-SourceRoot $sourceRootFull" in script
    assert '"win-unpacked"' in script
    assert '"meters-tool-webui-host.exe"' in script
    assert '"resources\\backend"' in script
    assert "exactly one _internal directory" in script
    assert "desktop-backend-dist" not in script
    assert "pyinstaller-desktop-backend" not in script

    assert 'path.dirname(process.execPath), "meters-tool-webui-host.exe"' in main
    assert "process.resourcesPath" not in main
    assert '"dist:win": "electron-builder --dir --win --x64"' in package
    assert '"icon": "assets/meters-icon.ico"' in package
    assert '"extraResources"' not in package
    assert '"portable"' not in package
    assert (REPO_ROOT / "desktop" / "assets" / "meters-icon.ico").is_file()
    assert (REPO_ROOT / "desktop" / "assets" / "meters-icon.png").is_file()


def test_desktop_native_theme_tracks_the_host_scoped_webui_cookie():
    main = DESKTOP_MAIN.read_text(encoding="utf-8-sig")

    assert 'const THEME_COOKIE_NAME = "meters-tool.webui.theme";' in main
    assert 'const THEME_COOKIE_URL = "http://127.0.0.1/";' in main
    assert 'new Set(["system", "light", "dark"])' in main
    assert "THEME_PREFERENCES.has(preference) ? preference : \"system\"" in main
    assert 'let preference = "system";' in main
    assert 'nativeTheme.themeSource = "system";' in main
    assert 'cookies.on("changed", (_event, cookie) =>' in main
    assert "cookie.name !== THEME_COOKIE_NAME" in main
    assert "cookie.domain" not in main
    assert "syncNativeThemePreference(cookies)" in main
    assert "await initialThemeSync;" in main

    for setting in (
        "nodeIntegration: false",
        "contextIsolation: true",
        "sandbox: true",
        "webSecurity: true",
    ):
        assert setting in main
    for unsupported_window_option in (
        "titleBarStyle",
        "titleBarOverlay",
        "frame: false",
        "preload:",
    ):
        assert unsupported_window_option not in main


def test_desktop_help_theme_bridge_uses_query_override_in_external_browser():
    main = DESKTOP_MAIN.read_text(encoding="utf-8-sig")

    assert 'target.origin === allowedOrigin && target.pathname.startsWith("/help/")' in main
    assert "nativeTheme.themeSource" in main
    assert "THEME_PREFERENCES.has(nativeTheme.themeSource)" in main
    assert 'searchParams.set("theme"' in main
    assert "shell.openExternal(target.href)" in main
    assert "shell.openExternal(url)" not in main
    assert 'return { action: "deny" }' in main


def test_python_windows_matrix_does_not_build_desktop_or_release():
    workflow = TESTS_WORKFLOW.read_text(encoding="utf-8")
    windows_matrix = workflow.split("  pytest-windows:", 1)[1].split("  windows-validation:", 1)[0]
    assert "build_desktop.ps1" not in windows_matrix
    assert "build_release.ps1" not in windows_matrix


def test_desktop_build_validates_help_artifact_layout():
    script = BUILD_DESKTOP.read_text(encoding="utf-8-sig")

    assert 'Join-Path $DesktopDirectory "_internal\\meters_tool_cli\\help"' in script
    assert 'Join-Path $DesktopDirectory "_internal\\meters_tool_webui\\static\\help"' in script
    for name in ("cli.html", "cli.zh-TW.html"):
        assert name in script
    for name in ("webui.html", "webui.zh-TW.html"):
        assert name in script
    for name in ("supported-models.html", "supported-models.zh-TW.html", "help.css"):
        assert name in script
    for fragment in (
        'Join-Path $cliHelpDirectory "webui.html"',
        'Join-Path $cliHelpDirectory "webui.zh-TW.html"',
        'Join-Path $webuiHelpDirectory "cli.html"',
        'Join-Path $webuiHelpDirectory "cli.zh-TW.html"',
    ):
        assert fragment in script
    assert 'Join-Path $DesktopDirectory "meters_tool_cli\\help"' in script
    assert 'Join-Path $DesktopDirectory "meters_tool_webui\\static\\help"' in script
