"""Behavior contracts for the Python release builders and formal acceptance.

These tests use fake build tools and a temporary Git repository. They protect
the release boundaries (one snapshot, one build, no overwrite, fixed full
test run, original-artifact handoff) without Windows, hardware, or a real
PyInstaller/Electron build; those run in the Windows packaging smoke and the
manual Build Windows workflow.
"""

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
BUILD_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "build-windows.yml"
OLD_CLI_BUILDER = REPO_ROOT / "scripts" / "build_cli_exe.ps1"
OLD_WEBUI_BUILDER = REPO_ROOT / "scripts" / "build_webui_exe.ps1"
OLD_RELEASE_CHECK = REPO_ROOT / "scripts" / "release-cli-check.ps1"


sys.path.insert(0, str(REPO_ROOT / "scripts"))
import desktop_bundle_smoke as runtime_smoke  # noqa: E402
import release_builders as builders  # noqa: E402
import release_tool as tool  # noqa: E402
from release_artifacts import (  # noqa: E402
    REQUIRED_BUNDLE_FILES,
    REQUIRED_EXES,
    release_names,
    verify_assets,
)


def git_at(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def source_repo(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    monkeypatch.setattr(builders, "ROOT", root)
    monkeypatch.setattr(builders, "TMP", root / ".tmp_tests")
    monkeypatch.setattr(tool, "TMP", root / ".tmp_tests")
    monkeypatch.setattr(runtime_smoke, "ROOT", root)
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
        '{"version":"4.0.0","packages":{"":{"version":"4.0.0"}}}', encoding="utf-8"
    )
    (root / "scripts").mkdir()
    (root / "scripts/meters-tool-windows.spec").write_text("# fixture\n", encoding="utf-8")
    for notice in builders.LICENSE_NOTICES:
        path = root / notice
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("notice\n", encoding="utf-8")
    (root / ".gitignore").write_text(".tmp_tests/\ndist/\nbuild/\nrelease/\n", encoding="utf-8")
    (root / "marker.txt").write_text("original", encoding="utf-8")
    git_at(root, "init")
    git_at(root, "config", "user.email", "fixture@example.invalid")
    git_at(root, "config", "user.name", "Fixture")
    git_at(root, "add", ".")
    git_at(root, "commit", "-m", "Fixture")
    return root


def make_bundle_files(bundle: Path) -> None:
    for relative in REQUIRED_BUNDLE_FILES:
        path = bundle / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fixture")
    (bundle / "resources").mkdir(parents=True, exist_ok=True)
    (bundle / "resources/app.asar").write_bytes(b"app")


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


def test_bundle_builder_runs_pyinstaller_and_copies_license_notices(source_repo):
    root = source_repo
    calls = []

    def invoke(name, *args, **kwargs):
        calls.append((name, args, kwargs))
        bundle = root / "dist/meters-tool"
        bundle.mkdir(parents=True)
        for exe in REQUIRED_EXES - {"Meters Tool.exe"}:
            (bundle / exe).write_bytes(b"fixture")
        (bundle / "_internal").mkdir()
        return ""

    bundle = builders.build_bundle(invoke=invoke, require_windows=False)
    assert bundle == root / "dist/meters-tool"
    [(name, args, kwargs)] = calls
    assert name == "build_windows_bundle"
    assert args[1:3] == ("-m", "PyInstaller")
    assert "--noconfirm" in args
    assert args[args.index("--distpath") + 1] == root / "dist"
    assert args[args.index("--workpath") + 1] == root / "build/pyinstaller-windows-bundle"
    assert args[-2:] == ("--source-root", root)
    assert kwargs["env"] == {"PYTHONPATH": str(root / "src")}
    for notice in builders.LICENSE_NOTICES:
        assert (bundle / notice).read_text(encoding="utf-8") == "notice\n"

    with pytest.raises(RuntimeError):
        builders.build_bundle("../outside", invoke=invoke, require_windows=False)
    with pytest.raises(RuntimeError):
        builders.build_bundle(work_root="../outside", invoke=invoke, require_windows=False)
    with pytest.raises(RuntimeError):
        builders.build_bundle(source_root="../outside", invoke=invoke, require_windows=False)
    assert len(calls) == 1


def test_desktop_builder_merges_shared_bundle_and_validates_layout(source_repo):
    root = source_repo
    calls = []

    def bundle_builder(dist, work, source, *, invoke):
        calls.append(("bundle", dist, work, source))
        make_bundle_files(source / "dist/meters-tool")

    def invoke(name, *args, **kwargs):
        calls.append((name, args, kwargs.get("cwd")))
        if name == "npm_dist_win":
            desktop = root / "dist/desktop/win-unpacked"
            desktop.mkdir(parents=True)
            (desktop / "Meters Tool.exe").write_bytes(b"electron")
            (desktop / "resources").mkdir()
            (desktop / "resources/app.asar").write_bytes(b"app")
        return ""

    # Stale owned outputs are replaced; unrelated files are left alone.
    stale = root / "dist/desktop/win-unpacked"
    stale.mkdir(parents=True)
    (stale / "stale.txt").touch()
    (root / "dist/keep.txt").touch()

    directory = builders.build_desktop(
        invoke=invoke, require_windows=False, bundle_builder=bundle_builder
    )
    assert directory == root / "dist/desktop/win-unpacked"
    assert [call[0] for call in calls] == ["bundle", "npm_ci", "npm_check", "npm_dist_win"]
    assert calls[0][1:] == (root / "dist", root / "build", root)
    assert all(call[2] == root / "desktop" for call in calls[1:])
    assert not (directory / "stale.txt").exists()
    assert (root / "dist/keep.txt").exists()
    for relative in REQUIRED_BUNDLE_FILES:
        assert (directory / relative).is_file(), relative
    builders.validate_desktop_directory(directory)

    (directory / "_internal/meters_tool_cli/help/webui.html").touch()
    with pytest.raises(RuntimeError, match="must not contain"):
        builders.validate_desktop_directory(directory)


def test_desktop_builder_refuses_linked_dist_ancestor(source_repo, tmp_path_factory):
    # Regression: dist itself is a symlink/junction to outside the source
    # tree while its children are ordinary directories.  Cleanup must be
    # refused before anything is deleted, preserving external sentinels.
    root = source_repo
    external = tmp_path_factory.mktemp("desktop-linked-dist")
    for name in ("desktop", "meters-tool"):
        (external / name).mkdir()
        (external / name / "sentinel.txt").write_text("keep", encoding="utf-8")
    link = root / "dist"
    if sys.platform == "win32":
        # Junctions do not need the symlink privilege on Windows.
        subprocess.run(
            ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(external)],
            check=True, capture_output=True,
        )
    else:
        link.symlink_to(external, target_is_directory=True)
    calls = []
    try:
        with pytest.raises(RuntimeError, match="linked"):
            builders.build_desktop(
                invoke=lambda *args, **kwargs: calls.append(args),
                require_windows=False,
                bundle_builder=lambda *args, **kwargs: calls.append(args),
            )
        assert calls == []
        for name in ("desktop", "meters-tool"):
            assert (external / name / "sentinel.txt").read_text(
                encoding="utf-8"
            ) == "keep"
    finally:
        if sys.platform == "win32":
            link.rmdir()
        else:
            link.unlink()


def test_desktop_builder_stops_when_npm_step_fails(source_repo):
    calls = []

    def invoke(name, *args, **kwargs):
        calls.append(name)
        raise RuntimeError("npm failed")

    with pytest.raises(RuntimeError, match="npm failed"):
        builders.build_desktop(
            invoke=invoke,
            require_windows=False,
            bundle_builder=lambda *args, **kwargs: None,
        )
    assert calls == ["npm_ci"]


def test_release_build_uses_one_snapshot_and_never_overwrites(source_repo):
    root = source_repo
    calls = []

    def invoke(name, *args, **kwargs):
        assert name == "build_distributions"
        source, destination = args[3], args[5]
        assert source != root
        assert (source / "marker.txt").read_text() == "original"
        calls.append(source)
        fake_distribution_build(destination)
        # The Desktop builder must use the same snapshot, not the working tree.
        (root / "marker.txt").write_text("changed", encoding="utf-8")
        return ""

    def desktop_builder(source, *, invoke):
        assert source == calls[0]
        assert (source / "marker.txt").read_text() == "original"
        calls.append(source)
        make_bundle_files(source / "dist/desktop/win-unpacked")

    directory = builders.build_release(
        root / ".tmp_tests/release",
        invoke=invoke,
        require_windows=False,
        desktop_builder=desktop_builder,
    )
    assert len(calls) == 2
    assert len(verify_assets(directory, "4.0.0")) == 4
    with pytest.raises(RuntimeError, match="refusing to overwrite"):
        builders.build_release(
            root / ".tmp_tests/release",
            invoke=invoke,
            require_windows=False,
            desktop_builder=desktop_builder,
        )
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
    builders.check_distribution_metadata(destination, "4.0.0")
    fake_distribution_build(destination, **{artifact: DISTRIBUTION_METADATA.replace(missing, b"")})
    with pytest.raises(RuntimeError, match=message):
        builders.check_distribution_metadata(destination, "4.0.0")


def test_source_version_and_output_guards(source_repo, tmp_path_factory):
    root = source_repo
    assert builders.clean_head()
    assert builders.version_of() == "4.0.0"
    with pytest.raises(RuntimeError):
        builders.version_of(requested="9.0.0")
    (root / "desktop/package-lock.json").write_text(
        '{"version":"3.0.0","packages":{"":{"version":"3.0.0"}}}', encoding="utf-8"
    )
    with pytest.raises(RuntimeError):
        builders.version_of()
    with pytest.raises(RuntimeError):
        builders.clean_head()
    with pytest.raises(RuntimeError):
        builders.output_path(root / ".." / "outside")
    with pytest.raises(RuntimeError):
        tool.new_run(root / "outside-tmp", "keysight-34461a")
    link = root / ".tmp_tests"
    assert builders.output_path(link / "run", link) == link / "run"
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
    ("tests", "not_run", "not_run"),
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
            if name == "uv_environment_check" and failure == "environment":
                self.commands[-1].update(exit_code=1, success=False)
                raise RuntimeError("fixture environment not synchronized")
            if name == "pytest_no_hardware":
                # The formal gate is fixed: complete suite, no hardware, once.
                assert args[1:-2] == tool.FULL_TEST_COMMAND
                assert args[-2] == "--basetemp"
                assert Path(args[-1]).name == "pytest-no-hardware"
                if failure == "tests":
                    self.commands[-1].update(exit_code=1, success=False)
                    raise RuntimeError("fixture tests failed")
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

    def fake_build(release_root, version, invoke=None):
        calls.append("build")
        directory = release_root / version
        directory.mkdir(parents=True)
        fake_distribution_build(directory)
        bundle = root / ".tmp_tests/built"
        make_bundle_files(bundle)
        tool.create_windows_zip(bundle, directory / release_names(version)[0], version)
        tool.write_checksums(directory, version)
        return directory

    def install(artifact, work, version, requirements, invoke):
        if failure == "wheel" and work.name == "wheel":
            raise RuntimeError("fixture failed")
        calls.append(work.name)

    monkeypatch.setattr(tool, "resolve_target", lambda target, resource: (
        target, "34461A", "SIM::34461A",
    ))
    monkeypatch.setattr(tool, "Runner", FakeRunner)
    monkeypatch.setattr(tool, "windows", lambda: None)
    monkeypatch.setattr(tool, "require_project_python", lambda: None)
    monkeypatch.setattr(tool, "build_release", fake_build)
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
    if failure:
        with pytest.raises(RuntimeError):
            tool.acceptance(output, "keysight-34461a", None, None)
    else:
        tool.acceptance(output, "keysight-34461a", None, None)
    report_path, = output.glob("*/*/report.json")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert calls.count("uv_environment_check") == 1
    assert calls.count("pytest_no_hardware") == (0 if failure == "environment" else 1)
    assert calls.count("build") == (0 if failure in {"environment", "tests"} else 1)
    assert report["schema_version"] == 1
    assert "test_mode" not in report
    assert "test_evidence" not in report
    commit = builders.clean_head()
    destination = root / ".tmp_tests/staged"
    assert report["standalone_cli_smoke"] == cli_status
    assert report["launcher_self_test"] == launcher_status
    if failure:
        assert report["status"] == "failed"
        expected_step = {
            "environment": "required-tools",
            "tests": "tests",
            "wheel": "wheel-install",
        }
        assert report["failed_step"] == expected_step.get(failure, "release-layout")
        assert report["pytest"]["status"] == (
            "NOT RUN" if failure == "environment" else "FAIL" if failure == "tests" else "PASS"
        )
        if failure == "environment":
            assert all(item["status"] == "NOT RUN" for item in report["steps"][2:])
        if failure in {"worker", "host"}:
            assert failure.title() in report["error"]
        assert report["steps"][-1]["status"] == "NOT RUN"
        with pytest.raises(RuntimeError):
            tool.stage(output, destination, "4.0.0", commit)
    else:
        assert report["status"] == "passed"
        assert report["pytest"]["status"] == "PASS"
        assert calls.count("preflight_cli") == calls.count("live_cli_plan_only") == 1
        assert all(step["status"] == "PASS" for step in report["steps"])
        assert set(report["artifact_hashes"]) == set(release_names("4.0.0"))
        tool.stage(output, destination, "4.0.0", commit)
        tool.verify_accepted(destination, report_path, "4.0.0", commit)
        with pytest.raises(RuntimeError):
            tool.verify_accepted(destination, report_path, "4.0.0", "b" * 40)
        (destination / release_names("4.0.0")[0]).write_bytes(b"replacement")
        (destination / "checksums.txt").unlink()
        tool.write_checksums(destination, "4.0.0")
        with pytest.raises(ValueError):
            tool.verify_accepted(destination, report_path, "4.0.0", commit)


def test_powershell_entries_are_thin_wrappers():
    entries = {
        BUILD_WINDOWS_BUNDLE: ("[string]$DistPath", "[string]$WorkRoot",
                               "[string]$SourceRoot", '"bundle"'),
        BUILD_DESKTOP: ("[string]$SourceRoot", '"desktop"'),
        BUILD_RELEASE: ("[string]$Version", "[string]$ReleaseRoot", '"release"'),
        RELEASE_ACCEPTANCE: ('[string]$Target = "keysight-34461a"', "[string]$Release",
                             "[string]$Resource", "[string]$OutputRoot", '"acceptance"'),
    }
    for path, contracts in entries.items():
        script = path.read_text(encoding="utf-8-sig")
        for contract in contracts:
            assert contract in script, (path, contract)
        assert "release_tool.py" in script
        assert "exit $LASTEXITCODE" in script
        # No second PowerShell build/acceptance implementation remains.
        for forbidden in ("PyInstaller", "npm", "Compress-Archive", "Expand-Archive",
                          "Get-FileHash", "build_windows_bundle.ps1",
                          "build_desktop.ps1", "build_release.ps1"):
            assert forbidden not in script, (path, forbidden)
    assert RELEASE_ACCEPTANCE.exists()
    assert not OLD_RELEASE_CHECK.exists()
    assert "TestMode" not in RELEASE_ACCEPTANCE.read_text(encoding="utf-8-sig")


@pytest.mark.windows_powershell
@pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell required")
def test_powershell_entry_rejects_non_simulator():
    assert shutil.which("powershell.exe")
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", str(RELEASE_ACCEPTANCE), "-Resource", "USB::FAKE"],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode != 0
    assert "matching simulator resource" in result.stdout + result.stderr


def test_windows_bundle_spec_defines_shared_onedir_contract():
    spec = WINDOWS_SPEC.read_text(encoding="utf-8-sig")

    assert BUILD_WINDOWS_BUNDLE.exists()
    assert WINDOWS_SPEC.exists()
    assert not OLD_CLI_BUILDER.exists()
    assert not OLD_WEBUI_BUILDER.exists()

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


def test_desktop_package_and_shell_contracts():
    main = DESKTOP_MAIN.read_text(encoding="utf-8-sig")
    package = DESKTOP_PACKAGE.read_text(encoding="utf-8-sig")

    assert not BUILD_DESKTOP_BACKEND.exists()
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


def test_manual_workflow_hands_off_only_accepted_artifacts():
    workflow = BUILD_WORKFLOW.read_text(encoding="utf-8")
    # Ordinary modes keep their entry points; acceptance staging and the
    # Draft download check go through the shared Python release tool.
    for mode in ("bundle", "desktop", "release", "release-acceptance"):
        assert f"- {mode}" in workflow
    assert "release_tool.py stage" in workflow
    assert "release_tool.py verify-assets" in workflow
    assert "test_mode" not in workflow
    assert "actions: read" not in workflow
    draft = workflow.split("  draft-release:", 1)[1]
    assert "inputs.build_mode == 'release-acceptance'" in draft
    assert "github.ref == 'refs/heads/main'" in draft
    assert "--draft" in draft
