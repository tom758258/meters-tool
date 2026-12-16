"""Shared Python builders for the Meters Windows bundle, Desktop and release.

The four PowerShell entry points are thin wrappers around ``release_tool.py``;
the build logic itself lives here so ordinary builds and formal release
acceptance share exactly one implementation.  Builders call third-party tools
(PyInstaller, npm/Electron Builder and ``python -m build``) directly and never
chain through PowerShell.
"""

from __future__ import annotations

import configparser
import email
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

from release_artifacts import (
    create_windows_zip,
    linked,
    release_names,
    write_checksums,
)

ROOT = Path(__file__).resolve().parents[1]
TMP = ROOT / ".tmp_tests"

LICENSE_NOTICES = (
    "LICENSE",
    "THIRD_PARTY_NOTICES.txt",
    "third_party/licenses/zeroconf-COPYING",
)
# The bundled zeroconf license notice was reviewed for this exact version.
REVIEWED_ZEROCONF_VERSION = "0.151.5"

CLI_HELP_FILES = (
    "cli.html",
    "cli.zh-TW.html",
    "supported-models.html",
    "supported-models.zh-TW.html",
    "help.css",
)
WEBUI_HELP_FILES = (
    "webui.html",
    "webui.zh-TW.html",
    "supported-models.html",
    "supported-models.zh-TW.html",
    "help.css",
)


class CommandError(RuntimeError):
    """A build/validation command failed; carries its exit code."""

    def __init__(self, name, exit_code):
        super().__init__(f"{name} failed (exit {exit_code})")
        self.exit_code = exit_code if isinstance(exit_code, int) and exit_code else 1


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def relative(path):
    return Path(path).relative_to(ROOT).as_posix()


def output_path(value, base=None, *, allow_base=False):
    """Resolve ``value`` under ``base`` (default: repository), rejecting links."""
    base = ROOT if base is None else Path(base)
    value = Path(value)
    path = Path(os.path.abspath(value if value.is_absolute() else ROOT / value))
    base = Path(os.path.abspath(base))
    require(
        path.is_relative_to(base) and (allow_base or path != base),
        "Only paths under .tmp_tests are allowed for release output"
        if base == TMP
        else "Output must stay within its permitted root",
    )
    for parent in (path, *path.parents):
        require(not linked(parent), "Linked output paths are not allowed")
        if parent == ROOT:
            break
    resolved = path.resolve()
    require(
        resolved.is_relative_to(base.resolve())
        and resolved.is_relative_to(ROOT.resolve()),
        "Output path escapes root",
    )
    return path


def _require_unlinked_under(path, root, label="build output"):
    """Reject ``path`` if it or any ancestor below ``root`` is a link.

    Checking only the final component is not enough: when an ancestor such
    as ``dist`` is a symlink/junction to outside the source tree, the
    lexical path still looks owned while deletion or writes would land in
    the linked target.  Validate every component before touching anything.
    """
    path = Path(os.path.abspath(path))
    root = Path(os.path.abspath(root))
    require(
        path.is_relative_to(root) and path != root,
        f"Desktop build path must stay under SourceRoot: {path}",
    )
    for component in (path, *path.parents):
        if component == root:
            break
        require(
            not linked(component),
            f"Refusing to use linked {label}: {component}",
        )
    require(
        path.resolve().is_relative_to(root.resolve()),
        f"Refusing to use {label} outside SourceRoot: {path}",
    )
    return path


def clean_env(extra=None):
    env = os.environ.copy()
    for key in (
        "PYTHONPATH",
        "PYTHONHOME",
        "VIRTUAL_ENV",
        "UV_INTERNAL__PYTHONHOME",
        "UV_PROJECT_ENVIRONMENT",
        "GH_TOKEN",
        "GITHUB_TOKEN",
        "PYTEST_ADDOPTS",
        "PYTEST_PLUGINS",
    ):
        env.pop(key, None)
    env.update(PYTHONNOUSERSITE="1", PYTHONUTF8="1")
    if extra:
        env.update(extra)
    return env


class Runner:
    """Run a command, optionally recording it for the acceptance report."""

    def __init__(self, logs=None):
        self.logs = logs
        self.commands = []
        self.env = clean_env()

    def __call__(self, name, *args, cwd=ROOT, timeout=None, env=None):
        argv = [str(arg) for arg in args]
        started = time.monotonic()
        print(f"[start] {name}", flush=True)
        result = None
        timed_out = False
        stdout = stderr = ""
        try:
            result = subprocess.run(
                argv,
                cwd=cwd,
                env=self.env if env is None else clean_env(env),
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
            stdout, stderr = result.stdout, result.stderr
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            stdout = (exc.stdout or b"").decode("utf-8", errors="replace")
            stderr = (exc.stderr or b"").decode("utf-8", errors="replace")
        finally:
            code = result.returncode if result is not None else None
            success = code == 0 and not timed_out
            out_path = err_path = None
            if self.logs is not None:
                out_path = self.logs / f"{name}.stdout.txt"
                err_path = self.logs / f"{name}.stderr.txt"
                out_path.write_text(stdout, encoding="utf-8")
                err_path.write_text(stderr, encoding="utf-8")
            else:
                if stdout:
                    print(stdout, end="")
                if stderr:
                    print(stderr, end="", file=sys.stderr)
            # Public evidence carries relative log references, not local argv
            # or environment values. Detailed output stays in the run directory.
            self.commands.append(
                {
                    "name": name,
                    "command": Path(argv[0]).name,
                    "arguments": [
                        arg
                        if not Path(arg).is_absolute()
                        else (
                            relative(Path(arg))
                            if Path(arg).is_relative_to(ROOT)
                            else Path(arg).name
                        )
                        for arg in argv[1:]
                    ],
                    "exit_code": code,
                    "duration_seconds": round(time.monotonic() - started, 3),
                    "stdout": relative(out_path) if out_path else None,
                    "stderr": relative(err_path) if err_path else None,
                    "stdout_text": None,
                    "stderr_text": None,
                    "success": success,
                    "timed_out": timed_out,
                    "error": None if success else "Command failed",
                }
            )
        if not success:
            raise CommandError(name, code)
        print(f"[passed] {name}", flush=True)
        return stdout


def git(*args):
    return subprocess.check_output(
        ["git", "-C", str(ROOT), *args], env=clean_env(), encoding="utf-8"
    ).strip()


def clean_head():
    require(
        not git("status", "--porcelain", "--untracked-files=all"),
        "Git working tree must be clean for release acceptance",
    )
    flags = git("ls-files", "-v").splitlines()
    require(
        not any(line[:1] == "S" or line[:1].islower() for line in flags),
        "Hidden tracked-file changes are not allowed",
    )
    return git("rev-parse", "HEAD")


def project(root=None):
    root = ROOT if root is None else Path(root)
    try:
        import tomllib
    except ImportError:  # Python 3.10 development environment (build depends on tomli).
        import tomli as tomllib

    return tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def version_of(root=None, requested=None, *, desktop=True):
    root = ROOT if root is None else Path(root)
    metadata = project(root)
    version = metadata["version"]
    release_names(version)
    require(metadata["name"] == "meters-tool", "Unexpected distribution name")
    require(
        not requested or requested == version,
        f"Release {requested} does not match package version {version}",
    )
    if desktop:
        package = json.loads((root / "desktop/package.json").read_text(encoding="utf-8"))
        lock = json.loads(
            (root / "desktop/package-lock.json").read_text(encoding="utf-8")
        )
        require(
            package["version"] == lock["version"] == lock["packages"][""]["version"]
            == version,
            "Python / Electron / lock version mismatch",
        )
    return version


def windows():
    require(
        os.name == "nt"
        and struct.calcsize("P") == 8
        and platform.machine().lower() in {"amd64", "x86_64"},
        "Windows x64 build environment required",
    )


def require_project_python():
    require(
        Path(sys.prefix).resolve() == (ROOT / ".venv").resolve(),
        "Run release tooling with the project .venv Python "
        "(uv sync --all-extras --locked --link-mode=copy)",
    )


def npm_command(*args):
    """Return an argv that runs npm without a shell.

    On Windows ``npm`` is a ``.cmd`` shim, which CreateProcess cannot launch
    directly, so run the bundled npm CLI with Node instead when available.
    """
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    require(npm, "npm executable not found")
    if os.name == "nt" and Path(npm).suffix.lower() in {".cmd", ".bat"}:
        cli = Path(npm).parent / "node_modules" / "npm" / "bin" / "npm-cli.js"
        node = shutil.which("node")
        if node and cli.is_file():
            return (node, cli, *args)
        return (os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", npm, *args)
    return (npm, *args)


def powershell(script, *args):
    return (
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        ROOT / "scripts" / script,
        *args,
    )


def check_distribution_metadata(directory, version):
    # Only build/packaging needs packaging; Draft verification runs without it.
    from packaging.markers import Marker
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name

    directory = Path(directory)
    metadata = project()
    extras = metadata.get("optional-dependencies", {})
    expected_requirements = {Requirement(raw) for raw in metadata.get("dependencies", [])}
    for extra, dependencies in extras.items():
        for raw in dependencies:
            requirement = Requirement(raw)
            marker = f'extra == "{canonicalize_name(extra)}"'
            if requirement.marker:
                marker = f"({requirement.marker}) and {marker}"
            requirement.marker = Marker(marker)
            expected_requirements.add(requirement)
    expected_extras = {canonicalize_name(extra) for extra in extras}
    _, wheel, sdist, _ = release_names(version)
    with zipfile.ZipFile(directory / wheel) as archive:
        prefix = f"meters_tool-{version}.dist-info/"
        wheel_metadata = email.message_from_bytes(archive.read(prefix + "METADATA"))
        entry_points = configparser.ConfigParser(interpolation=None)
        entry_points.read_string(archive.read(prefix + "entry_points.txt").decode("utf-8"))
        require(
            dict(entry_points["console_scripts"]) == metadata["scripts"],
            "Wheel entry points differ from project metadata",
        )
        require(
            all(
                any(name.startswith(package + "/") for name in archive.namelist())
                for package in ("meters_tool_core", "meters_tool_cli", "meters_tool_webui")
            ),
            "Wheel is missing an import package",
        )
    with tarfile.open(directory / sdist, "r:gz") as archive:
        member = archive.getmember(f"meters_tool-{version}/PKG-INFO")
        require(member.isfile(), "Invalid sdist metadata member")
        with archive.extractfile(member) as stream:
            sdist_metadata = email.message_from_binary_file(stream)
    for info in (wheel_metadata, sdist_metadata):
        require(
            info["Name"] == metadata["name"]
            and info["Version"] == version
            and info["Requires-Python"] == metadata["requires-python"],
            "Distribution metadata mismatch",
        )
        require(
            {Requirement(raw) for raw in info.get_all("Requires-Dist", [])}
            == expected_requirements,
            "Distribution dependency metadata mismatch",
        )
        require(
            {canonicalize_name(extra) for extra in info.get_all("Provides-Extra", [])}
            == expected_extras,
            "Distribution extra metadata mismatch",
        )


def snapshot(destination):
    """Copy tracked files from the working tree into one source snapshot."""
    destination = Path(destination)
    names = subprocess.check_output(
        ["git", "-C", str(ROOT), "ls-files", "-z"], env=clean_env()
    ).decode("utf-8").split("\0")
    for name in filter(None, names):
        source = ROOT / name
        require(
            source.resolve().is_relative_to(ROOT.resolve()) and not linked(source),
            "Unsafe tracked source path",
        )
        if not source.is_file():
            continue
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def _source_root(source_root):
    if source_root is None or str(source_root).strip() == "":
        return ROOT
    source = output_path(source_root, allow_base=True)
    require(source.is_dir(), f"SourceRoot directory not found: {source}")
    return source.resolve()


def build_bundle(
    dist_path="dist",
    work_root="build",
    source_root=None,
    *,
    invoke=None,
    require_windows=True,
):
    """Build the shared PyInstaller onedir bundle (CLI, Launcher, Host)."""
    if require_windows:
        windows()
    invoke = invoke or Runner()
    dist = output_path(dist_path, allow_base=True)
    work = output_path(work_root)
    source = _source_root(source_root)
    spec = ROOT / "scripts" / "meters-tool-windows.spec"
    require(spec.is_file(), f"PyInstaller spec not found: {spec}")
    require(
        struct.calcsize("P") == 8,
        "Windows x64 bundle requires a 64-bit Python environment.",
    )

    # Preserve project and LGPL library license notices in standalone and
    # Desktop bundles. Use SourceRoot so release builds use their snapshot.
    from importlib.metadata import version as installed_version

    zeroconf_version = installed_version("zeroconf")
    require(
        zeroconf_version == REVIEWED_ZEROCONF_VERSION,
        f"Bundled zeroconf version '{zeroconf_version}' differs from the reviewed "
        f"{REVIEWED_ZEROCONF_VERSION} license notice. "
        "Update third-party notices before building.",
    )
    for notice in LICENSE_NOTICES:
        require(
            (source / notice).is_file(),
            f"Required license notice not found: {source / notice}",
        )
    # PyInstaller --noconfirm replaces its output/work directories; a
    # linked child would redirect that deletion outside the source tree.
    _require_unlinked_under(dist / "meters-tool", dist)
    _require_unlinked_under(work / "pyinstaller-windows-bundle", work)

    invoke(
        "build_windows_bundle",
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--distpath",
        dist,
        "--workpath",
        work / "pyinstaller-windows-bundle",
        spec,
        "--",
        "--source-root",
        source,
        env={"PYTHONPATH": str(source / "src")},
    )

    bundle = dist / "meters-tool"
    require(bundle.is_dir(), f"Windows bundle directory not found: {bundle}")
    for notice in LICENSE_NOTICES:
        target = bundle / notice
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / notice, target)
    return bundle


def _remove_owned(path, source):
    """Remove a builder-owned output directory without following links."""
    path = _require_unlinked_under(path, source)
    if not path.exists():
        return
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def validate_desktop_directory(directory):
    directory = Path(directory)
    require(directory.is_dir(), f"Desktop directory not found: {directory}")
    for name in (
        "Meters Tool.exe",
        "meters-tool.exe",
        "meters-tool-webui-launcher.exe",
        "meters-tool-webui-host.exe",
    ):
        require(
            (directory / name).is_file(),
            f"Desktop directory is missing required executable: {directory / name}",
        )
    internal = [
        path
        for path in directory.rglob("*")
        if path.is_dir() and path.name.casefold() == "_internal"
    ]
    require(
        len(internal) == 1,
        "Desktop directory must contain exactly one _internal directory.",
    )
    require(
        internal[0].resolve() == (directory / "_internal").resolve(),
        "Desktop _internal directory must be shared at the application root.",
    )
    cli_help = directory / "_internal" / "meters_tool_cli" / "help"
    webui_help = directory / "_internal" / "meters_tool_webui" / "static" / "help"
    for help_dir, names, label in (
        (cli_help, CLI_HELP_FILES, "CLI"),
        (webui_help, WEBUI_HELP_FILES, "WebUI"),
    ):
        require(help_dir.is_dir(), f"{label} Help directory missing: {help_dir}")
        for name in names:
            require(
                (help_dir / name).is_file(),
                f"{label} Help file missing: {help_dir / name}",
            )
    require(
        not (cli_help / "webui.html").exists()
        and not (cli_help / "webui.zh-TW.html").exists(),
        "CLI Help must not contain WebUI Help files.",
    )
    require(
        not (webui_help / "cli.html").exists()
        and not (webui_help / "cli.zh-TW.html").exists(),
        "WebUI Help must not contain CLI Help files.",
    )
    require(
        not (directory / "meters_tool_cli" / "help").exists()
        and not (directory / "meters_tool_webui" / "static" / "help").exists(),
        "Duplicate Help outside _internal.",
    )
    require(
        not (directory / "resources" / "backend").exists(),
        "Desktop directory must not contain resources\\backend.",
    )
    require(
        not any(directory.rglob("*-portable.exe")),
        "Desktop directory build must not produce a portable executable.",
    )


def build_desktop(
    source_root=None,
    *,
    invoke=None,
    require_windows=True,
    bundle_builder=None,
):
    """Build the shared bundle plus the Electron Desktop directory."""
    if require_windows:
        windows()
    invoke = invoke or Runner()
    source = _source_root(source_root)
    desktop_root = source / "desktop"
    dist_root = source / "dist"
    build_root = source / "build"
    desktop_dist = dist_root / "desktop"
    shared_bundle = dist_root / "meters-tool"
    desktop_directory = desktop_dist / "win-unpacked"

    # Validate every path that will be deleted, built into, or used as a
    # working directory before removing anything, so a linked ancestor
    # (for example dist -> outside the repository) cannot redirect the
    # cleanup or the npm build into the linked target.
    for owned in (desktop_dist, shared_bundle):
        _require_unlinked_under(owned, source)
    _require_unlinked_under(desktop_root, source, "Desktop directory")
    _require_unlinked_under(build_root, source)
    for owned in (desktop_dist, shared_bundle):
        _remove_owned(owned, source)

    if bundle_builder is None:
        build_bundle(
            dist_root,
            build_root,
            source,
            invoke=invoke,
            require_windows=require_windows,
        )
    else:
        bundle_builder(dist_root, build_root, source, invoke=invoke)

    invoke("npm_ci", *npm_command("ci"), cwd=desktop_root)
    invoke("npm_check", *npm_command("run", "check"), cwd=desktop_root)
    invoke("npm_dist_win", *npm_command("run", "dist:win"), cwd=desktop_root)

    require(
        desktop_directory.is_dir(),
        f"Electron directory build did not produce: {desktop_directory}",
    )
    require(shared_bundle.is_dir(), f"Shared Windows bundle not found: {shared_bundle}")
    _require_unlinked_under(desktop_directory, source)
    _require_unlinked_under(shared_bundle, source)
    for entry in sorted(shared_bundle.iterdir()):
        require(not linked(entry), f"Linked build output: {entry}")
        target = desktop_directory / entry.name
        require(not linked(target), f"Linked build output: {target}")
        if entry.is_dir():
            shutil.copytree(entry, target, dirs_exist_ok=True)
        else:
            shutil.copy2(entry, target)

    validate_desktop_directory(desktop_directory)
    print(f"Desktop directory: {desktop_directory}")
    return desktop_directory


def build_release(
    release_root="release",
    version=None,
    *,
    invoke=None,
    require_windows=True,
    desktop_builder=None,
):
    """Build wheel, sdist, Windows ZIP and checksums from one source snapshot.

    An existing version directory is never overwritten or deleted; the caller
    must move or remove it explicitly before rebuilding the same version.
    """
    if require_windows:
        windows()
    invoke = invoke or Runner()
    version = version_of(requested=version)
    root = output_path(release_root, allow_base=True)
    root.mkdir(parents=True, exist_ok=True)
    destination = output_path(root / version)
    require(
        not destination.exists() and not linked(destination),
        f"Release output already exists; refusing to overwrite: {destination}. "
        "Move or remove that version directory yourself before rebuilding.",
    )
    destination.mkdir(parents=False, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix=f".build-{version}-", dir=root) as temp:
        source = Path(temp) / "source"
        source.mkdir()
        snapshot(source)
        version_of(source, version)
        invoke(
            "build_distributions",
            sys.executable,
            "-m",
            "build",
            source,
            "--outdir",
            destination,
        )
        if desktop_builder is None:
            build_desktop(
                source,
                invoke=invoke,
                require_windows=require_windows,
            )
        else:
            desktop_builder(source, invoke=invoke)
        create_windows_zip(
            source / "dist" / "desktop" / "win-unpacked",
            destination / release_names(version)[0],
            version,
        )
        check_distribution_metadata(destination, version)
        write_checksums(destination, version)
    print(f"release artifacts: {destination}")
    return destination
