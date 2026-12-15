from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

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
import desktop_bundle_smoke as runtime_smoke  # noqa: E402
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
        'dependencies = ["example-package>=1"]\n'
        '[project.optional-dependencies]\nall = ["extra-package>=2"]\n'
        'dev = ["windows-package; sys_platform == \'win32\'"]\n'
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


DISTRIBUTION_METADATA = (
    b"Name: meters-tool\nVersion: 4.0.0\nRequires-Python: >=3.10\n"
    b"Requires-Dist: Example_Package>=1\n"
    b"Provides-Extra: all\nRequires-Dist: extra-package>=2; extra == \"all\"\n"
    b"Provides-Extra: dev\n"
    b"Requires-Dist: Windows_Package; sys_platform == \"win32\" and extra == \"dev\"\n\n"
)


def fake_distribution_build(destination, *, wheel_metadata=DISTRIBUTION_METADATA,
                            sdist_metadata=DISTRIBUTION_METADATA):
    _, wheel, sdist, _ = release_names("4.0.0")
    with zipfile.ZipFile(destination / wheel, "w") as archive:
        archive.writestr("meters_tool-4.0.0.dist-info/METADATA", wheel_metadata)
        archive.writestr("meters_tool-4.0.0.dist-info/entry_points.txt",
                         "[console_scripts]\nmeters-tool = meters_tool_cli.cli:main\n")
        for package in ("meters_tool_core", "meters_tool_cli", "meters_tool_webui"):
            archive.writestr(f"{package}/__init__.py", "")
    with tarfile.open(destination / sdist, "w:gz") as archive:
        member = tarfile.TarInfo("meters_tool-4.0.0/PKG-INFO")
        member.size = len(sdist_metadata)
        archive.addfile(member, io.BytesIO(sdist_metadata))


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


@pytest.mark.parametrize("artifact", ["wheel_metadata", "sdist_metadata"])
@pytest.mark.parametrize("missing, message", [
    (b"Requires-Dist: Example_Package>=1\n", "dependency metadata"),
    (b"Provides-Extra: all\n", "extra metadata"),
    (b'Requires-Dist: Windows_Package; sys_platform == "win32" and extra == "dev"\n',
     "dependency metadata"),
])
def test_distribution_metadata_rejects_missing_declarations(source_repo, artifact, missing, message):
    destination = source_repo / ".tmp_tests/metadata"
    destination.mkdir(parents=True)
    fake_distribution_build(destination)
    tool.check_distribution_metadata(destination, "4.0.0")
    fake_distribution_build(destination, **{artifact: DISTRIBUTION_METADATA.replace(missing, b"")})
    with pytest.raises(RuntimeError, match=message):
        tool.check_distribution_metadata(destination, "4.0.0")


def test_source_version_and_output_guards(source_repo, tmp_path_factory):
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
    link = root / ".tmp_tests"
    assert tool.output_path(link / "run", link) == link / "run"
    outside = tmp_path_factory.mktemp("release-outside")
    if sys.platform == "win32":
        subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(outside)],
                       check=True, capture_output=True)
    else:
        link.symlink_to(outside, target_is_directory=True)
    try:
        with pytest.raises(RuntimeError, match="Linked output paths"):
            tool.new_run(link / "acceptance", "keysight-34461a")
        assert not list(outside.iterdir())
    finally:
        if sys.platform == "win32":
            link.rmdir()
        else:
            link.unlink()


@pytest.mark.parametrize("failure, cli_status, launcher_status", [
    (None, "passed", "passed"),
    ("environment", "not_run", "not_run"),
    ("wheel", "passed", "passed"),
    ("cli_version", "failed", "not_run"),
    ("launcher", "not_run", "failed"),
    ("manifest", "failed", "passed"),
    ("worker", "passed", "passed"),
    ("host", "passed", "passed"),
])
def test_acceptance_report_and_staging(source_repo, monkeypatch, failure,
                                       cli_status, launcher_status):
    root = source_repo
    calls = []

    class FakeRunner:
        def __init__(self, logs=None):
            self.commands = []
            self.env = {}

        def __call__(self, name, *args, **kwargs):
            calls.append(name)
            self.commands.append({"name": name, "exit_code": 0, "success": True})
            if name == "uv_environment_check":
                assert args == ("uv", "sync", "--check", "--locked", "--all-extras",
                                "--python", sys.executable)
                if failure == "environment":
                    self.commands[-1].update(exit_code=1, success=False)
                    raise RuntimeError("fixture environment not synchronized")
            if name == "live_cli_plan_only":
                assert "-PlanOnly" in args and "-SkipPreflight" in args
            if name == "standalone_cli_version":
                return "wrong" if failure == "cli_version" else "meters-tool 4.0.0"
            if name == "launcher_self_test" and failure == "launcher":
                self.commands[-1].update(exit_code=1, success=False)
                raise RuntimeError("fixture launcher failed")
            if name == "standalone_cli_manifest":
                if failure == "manifest":
                    return ""
                return json.dumps({
                    "event": "tool_manifest", "schema_version": 2, "tool_id": "meters",
                    "tool_version": "4.0.0", "worker_protocol": {
                        "compatibility_policy": "v3-only", "schema_versions": [3],
                    },
                })
            if name == "standalone_cli_simulator":
                Path(args[args.index("--csv") + 1]).write_text("value\n1\n", encoding="utf-8")
                return json.dumps({"event": "summary", "captured": 1, "errors": 0})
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
        static = bundle / "_internal/meters_tool_webui/static"
        for relative in ("index.html", "styles.css", "app.js", "help/webui.html",
                         "help/webui.zh-TW.html", "help/supported-models.html",
                         "help/supported-models.zh-TW.html", "help/help.css"):
            path = static / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        tool.create_windows_zip(bundle, directory / release_names(version)[0], version)
        tool.write_checksums(directory, version)
        return directory

    def select(commit, mode, cache, run_tests, **kwargs):
        from release_test_evidence import select_evidence
        return select_evidence(commit, mode, cache, run_tests,
                               actions=False, fingerprint=lambda: "a" * 64)

    def install(artifact, work, version, requirements, invoke):
        if failure == "wheel":
            raise RuntimeError("fixture failed")
        calls.append(work.name)

    monkeypatch.setattr(tool, "resolve_target", lambda target, resource: (
        target, "34461A", "SIM::34461A",
    ))
    monkeypatch.setattr(tool, "Runner", FakeRunner)
    monkeypatch.setattr(tool, "sys", SimpleNamespace(
        prefix=str(root / ".venv"), executable=sys.executable, stderr=sys.stderr,
    ))
    monkeypatch.setattr(tool, "build", fake_build)
    monkeypatch.setattr(tool, "select_evidence", select)
    monkeypatch.setattr(tool, "installed_smoke", install)
    def worker(*args):
        if failure == "worker":
            raise RuntimeError("fixture worker failed")

    def host(*args):
        if failure == "host":
            raise RuntimeError("fixture host failed")

    monkeypatch.setattr(runtime_smoke, "worker_smoke", worker)
    monkeypatch.setattr(runtime_smoke, "host_smoke", host)
    output = root / ".tmp_tests/acceptance"
    mode = "Auto" if failure == "environment" else "Full"
    if failure:
        with pytest.raises(RuntimeError):
            tool.acceptance(output, "keysight-34461a", None, None, mode)
    else:
        tool.acceptance(output, "keysight-34461a", None, None, mode)
    report_path, = output.glob("*/*/report.json")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert calls.count("uv_environment_check") == 1
    assert calls.count("build") == (0 if failure == "environment" else 1)
    assert calls.count("pytest_no_hardware") == (0 if failure == "environment" else 1)
    assert report["schema_version"] == 1
    commit = tool.clean_head()
    destination = root / ".tmp_tests/staged"
    assert report["standalone_cli_smoke"] == cli_status
    assert report["launcher_self_test"] == launcher_status
    if failure:
        assert report["status"] == "failed"
        expected_step = {"environment": "required-tools", "wheel": "wheel-install"}
        assert report["failed_step"] == expected_step.get(failure, "release-layout")
        if failure == "environment":
            assert report["test_evidence"] is None
            assert all(item["status"] == "NOT RUN" for item in report["steps"][2:])
        if failure in {"worker", "host"}:
            assert failure.title() in report["error"]
        assert report["steps"][-1]["status"] == "NOT RUN"
        with pytest.raises(RuntimeError):
            tool.stage(output, destination, "4.0.0", commit)
    else:
        assert report["status"] == "passed"
        assert calls.count("preflight_cli") == calls.count("live_cli_plan_only") == 1
        assert all(step["status"] == "PASS" for step in report["steps"])
        evidence = report["test_evidence"].copy()
        report["test_evidence"]["environment"] = ""
        report_path.write_text(json.dumps(report), encoding="utf-8")
        with pytest.raises(RuntimeError, match="Invalid release test evidence"):
            tool.stage(output, destination, "4.0.0", commit)
        report["test_evidence"] = evidence
        report_path.write_text(json.dumps(report), encoding="utf-8")
        tool.stage(output, destination, "4.0.0", commit)
        tool.verify_accepted(destination, report_path, "4.0.0", commit)

        monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
        report["test_mode"] = "Auto"
        report["test_evidence"] = {
            "commit": commit, "source": "github", "profile": evidence["profile"],
            "status": "passed", "repository": "owner/repo",
            "run_id": 12, "run_attempt": 2, "job_id": 33,
        }
        report_path.write_text(json.dumps(report), encoding="utf-8")
        tool.verify_accepted(destination, report_path, "4.0.0", commit)
        report["test_evidence"]["repository"] = "other/repo"
        report_path.write_text(json.dumps(report), encoding="utf-8")
        with pytest.raises(RuntimeError, match="Invalid release test evidence"):
            tool.verify_accepted(destination, report_path, "4.0.0", commit)
        report["test_evidence"]["repository"] = "owner/repo"
        report_path.write_text(json.dumps(report), encoding="utf-8")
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
