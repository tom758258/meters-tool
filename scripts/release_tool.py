"""Build, accept and transfer Meters release artifacts without hardware."""

from __future__ import annotations

import argparse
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
from datetime import datetime, timezone
from pathlib import Path

from desktop_bundle_smoke import smoke
from release_artifacts import (
    create_windows_zip, extract_windows_zip, linked, release_names,
    verify_assets, write_checksums,
)
from release_test_evidence import select_evidence, valid_evidence

ROOT = Path(__file__).resolve().parents[1]
TMP = ROOT / ".tmp_tests"
STEPS = ("git-source", "required-tools", "versions", "tests", "build-release",
         "release-layout", "wheel-install", "sdist-install", "preflight",
         "source-unchanged")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def relative(path):
    return path.relative_to(ROOT).as_posix()


def output_path(value, base=None, *, allow_base=False):
    base = ROOT if base is None else base
    path = Path(os.path.abspath(ROOT / value))
    base = Path(os.path.abspath(base))
    require(path.is_relative_to(base) and (allow_base or path != base),
            "Only paths under .tmp_tests are allowed for release output"
            if base == TMP else "Output must stay within its permitted root")
    for parent in (path, *path.parents):
        require(not linked(parent), "Linked output paths are not allowed")
        if parent == ROOT:
            break
    resolved = path.resolve()
    require(resolved.is_relative_to(base.resolve()) and resolved.is_relative_to(ROOT.resolve()),
            "Output path escapes root")
    return path


def clean_env():
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "UV_INTERNAL__PYTHONHOME",
                "UV_PROJECT_ENVIRONMENT", "METERS_RELEASE_CI_TOKEN", "GH_TOKEN",
                "GITHUB_TOKEN", "PYTEST_ADDOPTS", "PYTEST_PLUGINS"):
        env.pop(key, None)
    env.update(PYTHONNOUSERSITE="1", PYTHONUTF8="1")
    return env


class Runner:
    def __init__(self, logs=None):
        self.logs = logs
        self.commands = []
        self.env = clean_env()

    def __call__(self, name, *args, cwd=ROOT, timeout=1800):
        argv = [str(arg) for arg in args]
        started = time.monotonic()
        print(f"[start] {name}", flush=True)
        result = None
        timed_out = False
        stdout = stderr = ""
        try:
            result = subprocess.run(
                argv, cwd=cwd, env=self.env, capture_output=True,
                encoding="utf-8", errors="replace", timeout=timeout,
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
            self.commands.append({
                "name": name, "command": Path(argv[0]).name,
                "arguments": [arg if not Path(arg).is_absolute() else
                              (relative(Path(arg)) if Path(arg).is_relative_to(ROOT)
                               else Path(arg).name) for arg in argv[1:]],
                "exit_code": code, "duration_seconds": round(time.monotonic() - started, 3),
                "stdout": relative(out_path) if out_path else None,
                "stderr": relative(err_path) if err_path else None,
                "stdout_text": None, "stderr_text": None, "success": success,
                "timed_out": timed_out, "error": None if success else "Command failed",
            })
        require(success, f"{name} failed (exit {code})")
        print(f"[passed] {name}", flush=True)
        return stdout


def git(*args):
    return subprocess.check_output(
        ["git", "-C", str(ROOT), *args], env=clean_env(), encoding="utf-8"
    ).strip()


def clean_head():
    require(not git("status", "--porcelain", "--untracked-files=all"),
            "Git working tree must be clean for release acceptance")
    flags = git("ls-files", "-v").splitlines()
    require(not any(line[:1] == "S" or line[:1].islower() for line in flags),
            "Hidden tracked-file changes are not allowed")
    return git("rev-parse", "HEAD")


def project(root=None):
    root = ROOT if root is None else root
    try:
        import tomllib
    except ImportError:  # Python 3.10 development environment (build depends on tomli).
        import tomli as tomllib
    return tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def version_of(root=None, requested=None, *, desktop=True):
    root = ROOT if root is None else root
    metadata = project(root)
    version = metadata["version"]
    release_names(version)
    require(metadata["name"] == "meters-tool", "Unexpected distribution name")
    require(not requested or requested == version,
            f"Release {requested} does not match package version {version}")
    if desktop:
        package = json.loads((root / "desktop/package.json").read_text(encoding="utf-8"))
        lock = json.loads((root / "desktop/package-lock.json").read_text(encoding="utf-8"))
        require(package["version"] == lock["version"] == lock["packages"][""]["version"]
                == version, "Python / Electron / lock version mismatch")
    return version


def windows():
    require(os.name == "nt" and struct.calcsize("P") == 8
            and platform.machine().lower() in {"amd64", "x86_64"},
            "Windows x64 build environment required")


def powershell(script, *args):
    return ("powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", ROOT / "scripts" / script, *args)


def check_distribution_metadata(directory, version):
    # Only build/packaging needs packaging; Draft verification runs without it.
    from packaging.markers import Marker
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name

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
        require(dict(entry_points["console_scripts"]) == metadata["scripts"],
                "Wheel entry points differ from project metadata")
        require(all(any(name.startswith(package + "/") for name in archive.namelist())
                    for package in ("meters_tool_core", "meters_tool_cli", "meters_tool_webui")),
                "Wheel is missing an import package")
    with tarfile.open(directory / sdist, "r:gz") as archive:
        member = archive.getmember(f"meters_tool-{version}/PKG-INFO")
        require(member.isfile(), "Invalid sdist metadata member")
        with archive.extractfile(member) as stream:
            sdist_metadata = email.message_from_binary_file(stream)
    for info in (wheel_metadata, sdist_metadata):
        require(info["Name"] == metadata["name"] and info["Version"] == version
                and info["Requires-Python"] == metadata["requires-python"],
                "Distribution metadata mismatch")
        require({Requirement(raw) for raw in info.get_all("Requires-Dist", [])}
                == expected_requirements, "Distribution dependency metadata mismatch")
        require({canonicalize_name(extra) for extra in info.get_all("Provides-Extra", [])}
                == expected_extras, "Distribution extra metadata mismatch")


def snapshot(destination):
    names = subprocess.check_output(
        ["git", "-C", str(ROOT), "ls-files", "-z"], env=clean_env()
    ).decode("utf-8").split("\0")
    for name in filter(None, names):
        source = ROOT / name
        require(source.resolve().is_relative_to(ROOT) and not linked(source),
                "Unsafe tracked source path")
        if not source.is_file():
            continue
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def build(release_root, version=None, invoke=None):
    windows()
    invoke = invoke or Runner()
    version = version_of(requested=version)
    root = output_path(release_root, allow_base=True)
    root.mkdir(parents=True, exist_ok=True)
    destination = output_path(root / version)
    destination.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory(prefix=f".build-{version}-", dir=root) as temp:
        source = Path(temp) / "source"
        source.mkdir()
        snapshot(source)
        version_of(source, version)
        invoke("build_distributions", sys.executable, "-m", "build", source,
               "--outdir", destination)
        invoke("build_desktop", *powershell("build_desktop.ps1", "-SourceRoot", source))
        create_windows_zip(source / "dist/desktop/win-unpacked",
                           destination / release_names(version)[0], version)
        check_distribution_metadata(destination, version)
        write_checksums(destination, version)
    print(f"release artifacts: {destination}")
    return destination


def resolve_target(target, resource=None):
    from meters_tool_core import resolve_instrument_profile

    profile = resolve_instrument_profile(target)
    require(profile.model_id == target.strip().lower(), "Expected a registered validation target")
    expected = f"SIM::{profile.model}"
    require(not resource or resource.casefold() == expected.casefold(),
            "Release acceptance requires the matching simulator resource")
    return profile.model_id, profile.model, expected


INSTALL_CHECK = """
import sys
from importlib.metadata import distribution
from importlib.resources import files
import meters_tool_core, meters_tool_cli, meters_tool_webui
assert distribution('meters-tool').version == sys.argv[1]
for package, paths in (
    ('meters_tool_cli', ('help/cli.html', 'help/cli.zh-TW.html',
                        'help/supported-models.html', 'help/supported-models.zh-TW.html',
                        'help/help.css')),
    ('meters_tool_webui', ('static/index.html', 'static/styles.css', 'static/app.js',
                          'static/help/webui.html', 'static/help/webui.zh-TW.html',
                          'static/help/supported-models.html',
                          'static/help/supported-models.zh-TW.html', 'static/help/help.css')),
):
    for path in paths:
        assert files(package).joinpath(*path.split('/')).is_file(), path
"""


def installed_smoke(artifact, work, version, requirements, invoke):
    work.mkdir()
    venv = work / "venv"
    invoke(f"{work.name}_create_venv", sys.executable, "-m", "venv", venv)
    python = venv / "Scripts/python.exe"
    invoke(f"{work.name}_locked_dependencies", "uv", "pip", "sync", "--require-hashes",
           "--python", python, "--link-mode", "copy", requirements, cwd=work)
    invoke(f"{work.name}_install", "uv", "pip", "install", "--no-deps", "--python",
           python, "--link-mode", "copy", artifact, cwd=work)
    invoke(f"{work.name}_imports_and_version", python, "-I", "-c", INSTALL_CHECK,
           version, cwd=work)
    scripts = venv / "Scripts"
    for entry in ("meters-tool", "meters-tool-webui", "meters-tool-webui-launcher"):
        require((scripts / f"{entry}.exe").is_file(), "Missing installed entry point")
    cli = scripts / "meters-tool.exe"
    require(invoke(f"{work.name}_cli_version", cli, "--version", cwd=work).strip()
            == f"meters-tool {version}", "Installed CLI version mismatch")
    invoke(f"{work.name}_cli_help", cli, "--help", cwd=work)
    invoke(f"{work.name}_webui_help", scripts / "meters-tool-webui.exe", "--help", cwd=work)


def smoke_release(directory, work, version, target, resource, invoke, *, basic=False):
    verify_assets(directory, version)
    check_distribution_metadata(directory, version)
    bundle = extract_windows_zip(directory / release_names(version)[0],
                                 work / "Windows 封裝測試", version)
    _, model, resource = resolve_target(target, resource)
    smoke(bundle, work / "runtime", version, model, resource, invoke, invoke.env, basic=basic)
    if not basic:
        requirements = work / "requirements.txt"
        invoke("export_locked_runtime", "uv", "export", "--locked", "--extra", "all",
               "--no-dev", "--no-emit-project", "--format", "requirements-txt",
               "--output-file", requirements)
        installed_smoke(directory / release_names(version)[1], work / "wheel", version,
                        requirements, invoke)
        installed_smoke(directory / release_names(version)[2], work / "sdist", version,
                        requirements, invoke)


def new_run(output_root, target):
    root = output_path(output_root, TMP)
    parent = output_path(root / target, TMP)
    parent.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=datetime.now().strftime("%Y%m%d-%H%M%S-"),
                                 dir=parent))


def acceptance(output_root, target, requested, resource, mode):
    target, model, resource = resolve_target(target, resource)
    version = version_of(requested=requested, desktop=False)
    work = new_run(output_root, target)
    invoke = Runner(work)
    report = {
        "schema_version": 1, "kind": "release_acceptance",
        "name": "Meters Tool Release Acceptance", "target_release": version,
        "package_name": "meters-tool", "package_version": version, "git_head": None,
        "final_git_head": None, "target": target, "model_id": target,
        "expected_model": model, "resource": resource,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "validation_mode": "release_acceptance_no_hardware", "output_dir": relative(work),
        "final_release_dir": None, "artifact_paths": {
            "output_dir": relative(work), "final_release_dir": None,
            "report": relative(work / "report.json"), "summary": relative(work / "summary.md"),
            "checksums": None, "windows_bundle_zip": None, "desktop_portable_exe": None,
            "wheel": None, "sdist": None,
        }, "checksum_validation": "not_run", "standalone_cli_smoke": "not_run",
        "launcher_self_test": "not_run", "artifacts": [], "status": "failed",
        "failed_step": None, "error": None, "commands": invoke.commands,
        "test_mode": mode, "test_evidence": None, "artifact_hashes": None,
        "steps": [{"name": name, "status": "NOT RUN", "exit_code": None,
                   "duration_seconds": None} for name in STEPS],
    }

    def step(name, operation):
        item = next(item for item in report["steps"] if item["name"] == name)
        started = time.monotonic()
        try:
            result = operation()
        except Exception as exc:
            item.update(status="FAIL", exit_code=1)
            report["failed_step"] = name
            report["error"] = report["error"] or f"{name} failed ({type(exc).__name__}); see local logs."
            print(report["error"], file=sys.stderr)
            (work / "failure.txt").write_text(str(exc) + "\n", encoding="utf-8")
            raise
        else:
            item.update(status="PASS", exit_code=0)
            return result
        finally:
            item["duration_seconds"] = round(time.monotonic() - started, 3)

    def tools():
        windows()
        require(Path(sys.prefix).resolve() == (ROOT / ".venv").resolve(),
                "Run release acceptance with the project .venv Python")
        for name, command in (
            ("git_version", ("git", "--version")),
            ("uv_version", ("uv", "--version")),
            ("python_version", (sys.executable, "--version")),
            ("node_version", ("node", "--version")),
            ("npm_version", ("npm.cmd", "--version")),
            ("pyinstaller_version", (sys.executable, "-m", "PyInstaller", "--version")),
            ("tkinter_check", (sys.executable, "-c", "import tkinter")),
        ):
            invoke(name, *command)
        try:
            invoke("uv_environment_check", "uv", "sync", "--check", "--locked",
                   "--all-extras", "--python", sys.executable)
        except RuntimeError:
            print("Synchronize the project environment: "
                  "uv sync --all-extras --locked --link-mode=copy", file=sys.stderr)
            raise

    def tests():
        def full():
            invoke("pytest_no_hardware", sys.executable, "-m", "pytest", "tests", "-q",
                   "-rs", "-m", "not hardware", "-p", "no:cacheprovider", "--basetemp",
                   work / "pytest-no-hardware")
            require(clean_head() == report["git_head"], "Test source changed")
        report["test_evidence"] = select_evidence(
            report["git_head"], mode, output_path(TMP / "release_test_evidence.json", TMP),
            full, actions=os.environ.get("GITHUB_ACTIONS") == "true",
        )

    def layout():
        report["checksum_validation"] = "failed"
        hashes = verify_assets(directory, version)
        report["artifact_hashes"] = hashes
        for kind, name in zip(("windows_bundle_zip", "wheel", "sdist", "checksums"),
                              release_names(version)):
            path = relative(directory / name)
            report["artifact_paths"][kind] = path
            if kind != "checksums":
                report["artifacts"].append({
                    "type": kind, "path": path, "filename": name,
                    "sha256": hashes[name], "package_version": version,
                })
        report["checksum_validation"] = "passed"
        check_distribution_metadata(directory, version)
        bundle = extract_windows_zip(directory / release_names(version)[0],
                                     work / "Windows 封裝測試", version)
        smoke(bundle, work / "runtime", version, model, resource, invoke, invoke.env,
              report=report)
        invoke("export_locked_runtime", "uv", "export", "--locked", "--extra", "all",
               "--no-dev", "--no-emit-project", "--format", "requirements-txt",
               "--output-file", work / "requirements.txt")

    def preflight():
        invoke("preflight_cli", *powershell("preflight-cli.ps1", "-Target", target,
                                           "-OutputRoot", work / "preflight"))
        invoke("live_cli_plan_only", *powershell(
            "live-cli-check.ps1", "-Target", target, "-Connection", "usb",
            "-Resource", resource, "-Suite", "minimal", "-PlanOnly", "-SkipPreflight",
        ))

    def unchanged():
        invoke("git_diff_check_final", "git", "diff", "--check")
        report["final_git_head"] = clean_head()
        require(report["git_head"] == report["final_git_head"], "Git HEAD changed")
        verify_assets(directory, version, accepted_hashes=report["artifact_hashes"])

    try:
        report["git_head"] = step("git-source", clean_head)
        step("required-tools", tools)
        step("versions", lambda: version_of(requested=version))
        step("tests", tests)
        directory = step("build-release", lambda: build(work / "release", version, invoke))
        report["final_release_dir"] = report["artifact_paths"]["final_release_dir"] = relative(directory)
        step("release-layout", layout)
        for label, name in zip(("wheel", "sdist"), release_names(version)[1:3]):
            step(f"{label}-install", lambda: installed_smoke(
                directory / name, work / label, version, work / "requirements.txt", invoke
            ))
        step("preflight", preflight)
        step("source-unchanged", unchanged)
        report["status"] = "passed"
    except Exception:
        pass  # The failed stage and private log are recorded above.
    finally:
        (work / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        summary = ["# Meters Tool Release Acceptance Summary", "",
                   f"- Package: meters-tool {version}", f"- Git HEAD: {report['git_head']}",
                   f"- Target release: {version}", f"- Target: {target}",
                   f"- Expected model: {model}", f"- Resource: {resource}",
                   f"- Status: {report['status']}", f"- Test mode: {mode}",
                   "- Validation mode: release_acceptance_no_hardware",
                   f"- Output directory: {relative(work)}",
                   f"- Checksum validation: {report['checksum_validation']}",
                   f"- Standalone CLI smoke: {report['standalone_cli_smoke']}",
                   f"- Launcher self-test: {report['launcher_self_test']}",
                   f"- Report: {relative(work / 'report.json')}",
                   f"- Final release directory: {report['final_release_dir']}", "",
                   "## Steps", *[f"- {item['name']}: {item['status']}" for item in report["steps"]]]
        if report["error"]:
            summary.append(f"- Error: {report['error']}")
        summary.extend(["", "## Artifacts", *[
            f"- {name}: {digest}" for name, digest in (report["artifact_hashes"] or {}).items()
        ]])
        summary.extend(["", "## Commands", *[
            f"- {item['name']}: exit_code={item['exit_code']} success={item['success']}"
            for item in invoke.commands
        ]])
        (work / "summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print(f"release acceptance {report['status']}: {version}")
    print(f"summary: {relative(work / 'summary.md')}")
    require(report["status"] == "passed", "Release acceptance failed")
    print(f"GitHub Release upload directory: {report['final_release_dir']}")


def validate_report(report, version, commit):
    require(all(report.get(key) == value for key, value in {
        "schema_version": 1, "kind": "release_acceptance", "package_name": "meters-tool",
        "package_version": version, "target_release": version, "git_head": commit,
        "final_git_head": commit, "validation_mode": "release_acceptance_no_hardware",
        "status": "passed", "failed_step": None, "error": None, "checksum_validation": "passed",
        "standalone_cli_smoke": "passed", "launcher_self_test": "passed",
    }.items()), "Acceptance report does not pass for this version and commit")
    require([(item["name"], item["status"], item["exit_code"]) for item in report["steps"]]
            == [(name, "PASS", 0) for name in STEPS], "Acceptance steps incomplete")
    require(valid_evidence(report["test_evidence"], commit, report["test_mode"],
                           repository=os.environ.get("GITHUB_REPOSITORY")),
            "Invalid release test evidence")
    hashes = report["artifact_hashes"]
    require(isinstance(hashes, dict) and set(hashes) == set(release_names(version)),
            "Missing accepted artifact hashes")
    return hashes


def verify_accepted(directory, report_path, version, commit):
    report = json.loads(report_path.read_text(encoding="utf-8"))
    hashes = validate_report(report, version, commit)
    return verify_assets(directory, version, accepted_hashes=hashes)


def stage(output_root, destination, version, commit):
    root = output_path(output_root, TMP)
    reports = list(root.glob("*/*/report.json"))
    require(len(reports) == 1, "Expected exactly one acceptance report")
    report_path = output_path(reports[0], TMP)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    hashes = validate_report(report, version, commit)
    require(git("rev-parse", "HEAD") == commit, "Checkout commit mismatch")
    source = output_path(report["final_release_dir"], TMP)
    require(source == report_path.parent / "release" / version, "Wrong accepted release directory")
    verify_assets(source, version, accepted_hashes=hashes)
    destination = output_path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    for name in release_names(version):
        shutil.copy2(source / name, destination / name)
    verify_assets(destination, version, accepted_hashes=hashes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("build")
    p.add_argument("--release-root", default="release", type=Path)
    p.add_argument("--version")
    p = commands.add_parser("acceptance")
    p.add_argument("--output-root", default=".tmp_tests/release_acceptance", type=Path)
    p.add_argument("--target", default="keysight-34461a")
    p.add_argument("--release")
    p.add_argument("--resource")
    p.add_argument("--test-mode", choices=("Auto", "Full"), default="Auto")
    p = commands.add_parser("smoke")
    folder = p.add_mutually_exclusive_group(required=True)
    folder.add_argument("--directory", type=Path)
    folder.add_argument("--bundle", type=Path)
    p.add_argument("--work", required=True, type=Path)
    p.add_argument("--basic", action="store_true")
    p = commands.add_parser("stage")
    p.add_argument("--output-root", required=True, type=Path)
    p.add_argument("--destination", required=True, type=Path)
    p.add_argument("--version", required=True)
    p.add_argument("--commit", required=True)
    p = commands.add_parser("verify-assets")
    p.add_argument("--directory", required=True, type=Path)
    p.add_argument("--version", required=True)
    p.add_argument("--report", type=Path)
    p.add_argument("--commit")
    args = parser.parse_args()
    if args.command == "build":
        build(args.release_root, args.version)
    elif args.command == "acceptance":
        acceptance(args.output_root, args.target, args.release, args.resource, args.test_mode)
    elif args.command == "smoke":
        windows()
        version = version_of()
        work = output_path(args.work, TMP)
        work.mkdir(parents=True, exist_ok=False)
        invoke = Runner()
        if args.directory:
            smoke_release(output_path(args.directory), work, version, "keysight-34461a",
                          None, invoke, basic=args.basic)
        else:
            _, model, resource = resolve_target("keysight-34461a")
            smoke(output_path(args.bundle), work / "runtime", version, model, resource,
                  invoke, invoke.env, basic=args.basic)
    elif args.command == "stage":
        stage(args.output_root, args.destination, args.version, args.commit)
    elif args.report:
        require(args.commit, "A report requires an expected commit")
        verify_accepted(args.directory, args.report, args.version, args.commit)
    else:
        require(not args.commit, "A commit requires an acceptance report")
        verify_assets(args.directory, args.version)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Release tooling failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
