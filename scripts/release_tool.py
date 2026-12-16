"""Build, accept and transfer Meters release artifacts without hardware.

Ordinary bundle/desktop/release builds and the formal release acceptance share
the Python builders in ``release_builders.py``.  Formal acceptance always runs
the complete no-hardware test suite once, in order, on a clean committed
tree; it never reuses results from an earlier run.  Only the artifacts built
and verified by that same acceptance run are handed off for an optional,
main-only Draft Release, which this tool never creates itself.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from desktop_bundle_smoke import smoke
from release_artifacts import (
    create_windows_zip,
    extract_windows_zip,
    release_names,
    verify_assets,
    write_checksums,
)
from release_builders import (
    TMP,
    CommandError,
    Runner,
    build_bundle,
    build_desktop,
    build_release,
    check_distribution_metadata,
    clean_head,
    git,
    npm_command,
    output_path,
    powershell,
    relative,
    require,
    require_project_python,
    version_of,
    windows,
)

# Re-exported for the acceptance flow and its tests.
__all__ = [
    "STEPS",
    "acceptance",
    "build_bundle",
    "build_desktop",
    "build_release",
    "check_distribution_metadata",
    "clean_head",
    "create_windows_zip",
    "extract_windows_zip",
    "installed_smoke",
    "main",
    "new_run",
    "output_path",
    "resolve_target",
    "stage",
    "verify_accepted",
    "verify_assets",
    "version_of",
    "write_checksums",
]


STEPS = (
    "git-source",
    "required-tools",
    "versions",
    "tests",
    "build-release",
    "release-layout",
    "wheel-install",
    "sdist-install",
    "preflight",
    "source-unchanged",
)

FULL_TEST_COMMAND = (
    "-E",
    "-s",
    "-m",
    "pytest",
    "tests",
    "-q",
    "-rs",
    "-m",
    "not hardware",
    "-p",
    "no:cacheprovider",
)


def resolve_target(target, resource=None):
    from meters_tool_core import resolve_instrument_profile

    profile = resolve_instrument_profile(target)
    require(
        profile.model_id == target.strip().lower(),
        "Expected a registered validation target",
    )
    expected = f"SIM::{profile.model}"
    require(
        not resource or resource.casefold() == expected.casefold(),
        "Release acceptance requires the matching simulator resource",
    )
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
    """Install one artifact into a fresh venv with locked dependencies."""
    work.mkdir()
    venv = work / "venv"
    invoke(f"{work.name}_create_venv", sys.executable, "-m", "venv", venv)
    python = venv / "Scripts/python.exe"
    invoke(
        f"{work.name}_locked_dependencies",
        "uv",
        "pip",
        "sync",
        "--require-hashes",
        "--python",
        python,
        "--link-mode",
        "copy",
        requirements,
        cwd=work,
    )
    invoke(
        f"{work.name}_install",
        "uv",
        "pip",
        "install",
        "--no-deps",
        "--python",
        python,
        "--link-mode",
        "copy",
        artifact,
        cwd=work,
    )
    invoke(
        f"{work.name}_imports_and_version",
        python,
        "-I",
        "-c",
        INSTALL_CHECK,
        version,
        cwd=work,
    )
    scripts = venv / "Scripts"
    for entry in ("meters-tool", "meters-tool-webui", "meters-tool-webui-launcher"):
        require((scripts / f"{entry}.exe").is_file(), "Missing installed entry point")
    cli = scripts / "meters-tool.exe"
    require(
        invoke(f"{work.name}_cli_version", cli, "--version", cwd=work).strip()
        == f"meters-tool {version}",
        "Installed CLI version mismatch",
    )
    invoke(f"{work.name}_cli_help", cli, "--help", cwd=work)
    invoke(f"{work.name}_webui_help", scripts / "meters-tool-webui.exe", "--help", cwd=work)


def smoke_release(directory, work, version, target, resource, invoke, *, basic=False):
    verify_assets(directory, version)
    check_distribution_metadata(directory, version)
    bundle = extract_windows_zip(
        directory / release_names(version)[0], work / "Windows 封裝測試", version
    )
    _, model, resource = resolve_target(target, resource)
    smoke(
        bundle,
        work / "runtime",
        version,
        model,
        resource,
        invoke,
        invoke.env,
        basic=basic,
    )
    if not basic:
        requirements = work / "requirements.txt"
        invoke(
            "export_locked_runtime",
            "uv",
            "export",
            "--locked",
            "--extra",
            "all",
            "--no-dev",
            "--no-emit-project",
            "--format",
            "requirements-txt",
            "--output-file",
            requirements,
        )
        installed_smoke(
            directory / release_names(version)[1], work / "wheel", version, requirements, invoke
        )
        installed_smoke(
            directory / release_names(version)[2], work / "sdist", version, requirements, invoke
        )


def new_run(output_root, target):
    root = output_path(output_root, TMP)
    parent = output_path(root / target, TMP)
    parent.mkdir(parents=True, exist_ok=True)
    return Path(
        tempfile.mkdtemp(
            prefix=datetime.now().strftime("%Y%m%d-%H%M%S-"),
            dir=parent,
        )
    )


def acceptance(output_root, target, requested, resource):
    target, model, resource = resolve_target(target, resource)
    version = version_of(requested=requested, desktop=False)
    work = new_run(output_root, target)
    invoke = Runner(work)
    report = {
        "schema_version": 1,
        "kind": "release_acceptance",
        "name": "Meters Tool Release Acceptance",
        "target_release": version,
        "package_name": "meters-tool",
        "package_version": version,
        "git_head": None,
        "final_git_head": None,
        "target": target,
        "model_id": target,
        "expected_model": model,
        "resource": resource,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "validation_mode": "release_acceptance_no_hardware",
        "output_dir": relative(work),
        "final_release_dir": None,
        "artifact_paths": {
            "output_dir": relative(work),
            "final_release_dir": None,
            "report": relative(work / "report.json"),
            "summary": relative(work / "summary.md"),
            "checksums": None,
            "windows_bundle_zip": None,
            "desktop_portable_exe": None,
            "wheel": None,
            "sdist": None,
        },
        "checksum_validation": "not_run",
        "standalone_cli_smoke": "not_run",
        "launcher_self_test": "not_run",
        "artifacts": [],
        "status": "failed",
        "failed_step": None,
        "error": None,
        "commands": invoke.commands,
        "pytest": {
            "command": "python " + " ".join(FULL_TEST_COMMAND) + " --basetemp <run>/pytest-no-hardware",
            "status": "NOT RUN",
        },
        "artifact_hashes": None,
        "steps": [
            {"name": name, "status": "NOT RUN", "exit_code": None, "duration_seconds": None}
            for name in STEPS
        ],
    }
    directory = None

    def step(name, operation):
        item = next(item for item in report["steps"] if item["name"] == name)
        started = time.monotonic()
        try:
            result = operation()
        except Exception as exc:
            item.update(status="FAIL", exit_code=1)
            report["failed_step"] = name
            report["error"] = report["error"] or (
                f"{name} failed ({type(exc).__name__}); see local logs."
            )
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
        require_project_python()
        for name, command in (
            ("git_version", ("git", "--version")),
            ("uv_version", ("uv", "--version")),
            ("python_version", (sys.executable, "--version")),
            ("node_version", ("node", "--version")),
            ("npm_version", npm_command("--version")),
            ("pyinstaller_version", (sys.executable, "-m", "PyInstaller", "--version")),
            ("tkinter_check", (sys.executable, "-c", "import tkinter")),
        ):
            invoke(name, *command)
        try:
            invoke(
                "uv_environment_check",
                "uv",
                "sync",
                "--check",
                "--locked",
                "--all-extras",
                "--python",
                sys.executable,
            )
        except RuntimeError:
            print(
                "Synchronize the project environment: "
                "uv sync --all-extras --locked --link-mode=copy",
                file=sys.stderr,
            )
            raise

    def tests():
        # Fixed formal gate: the complete no-hardware suite, once, in order.
        # No earlier result is consulted and no subset is substituted.
        report["pytest"]["status"] = "FAIL"
        invoke(
            "pytest_no_hardware",
            sys.executable,
            *FULL_TEST_COMMAND,
            "--basetemp",
            work / "pytest-no-hardware",
        )
        require(clean_head() == report["git_head"], "Test source changed")
        report["pytest"]["status"] = "PASS"

    def layout():
        report["checksum_validation"] = "failed"
        hashes = verify_assets(directory, version)
        report["artifact_hashes"] = hashes
        for kind, name in zip(
            ("windows_bundle_zip", "wheel", "sdist", "checksums"),
            release_names(version),
        ):
            path = relative(directory / name)
            report["artifact_paths"][kind] = path
            if kind != "checksums":
                report["artifacts"].append(
                    {
                        "type": kind,
                        "path": path,
                        "filename": name,
                        "sha256": hashes[name],
                        "package_version": version,
                    }
                )
        report["checksum_validation"] = "passed"
        check_distribution_metadata(directory, version)
        bundle = extract_windows_zip(
            directory / release_names(version)[0],
            work / "Windows 封裝測試",
            version,
        )
        smoke(bundle, work / "runtime", version, model, resource, invoke, invoke.env, report=report)
        invoke(
            "export_locked_runtime",
            "uv",
            "export",
            "--locked",
            "--extra",
            "all",
            "--no-dev",
            "--no-emit-project",
            "--format",
            "requirements-txt",
            "--output-file",
            work / "requirements.txt",
        )

    def preflight():
        invoke(
            "preflight_cli",
            *powershell(
                "preflight-cli.ps1", "-Target", target, "-OutputRoot", work / "preflight"
            ),
        )
        invoke(
            "live_cli_plan_only",
            *powershell(
                "live-cli-check.ps1",
                "-Target",
                target,
                "-Connection",
                "usb",
                "-Resource",
                resource,
                "-Suite",
                "minimal",
                "-PlanOnly",
                "-SkipPreflight",
            ),
        )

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
        directory = step(
            "build-release",
            lambda: build_release(work / "release", version, invoke=invoke),
        )
        report["final_release_dir"] = report["artifact_paths"]["final_release_dir"] = relative(
            directory
        )
        step("release-layout", layout)
        for label, name in zip(("wheel", "sdist"), release_names(version)[1:3]):

            def install(label=label, name=name):
                installed_smoke(
                    directory / name, work / label, version, work / "requirements.txt", invoke
                )

            step(f"{label}-install", install)
        step("preflight", preflight)
        step("source-unchanged", unchanged)
        report["status"] = "passed"
    except Exception:
        pass  # The failed stage and private log are recorded above.
    finally:
        (work / "report.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        summary = [
            "# Meters Tool Release Acceptance Summary",
            "",
            f"- Package: meters-tool {version}",
            f"- Git HEAD: {report['git_head']}",
            f"- Target release: {version}",
            f"- Target: {target}",
            f"- Expected model: {model}",
            f"- Resource: {resource}",
            f"- Status: {report['status']}",
            "- Validation mode: release_acceptance_no_hardware",
            f"- Full no-hardware pytest: {report['pytest']['status']}",
            f"- Output directory: {relative(work)}",
            f"- Checksum validation: {report['checksum_validation']}",
            f"- Standalone CLI smoke: {report['standalone_cli_smoke']}",
            f"- Launcher self-test: {report['launcher_self_test']}",
            f"- Report: {relative(work / 'report.json')}",
            f"- Final release directory: {report['final_release_dir']}",
            "",
            "## Steps",
            *[f"- {item['name']}: {item['status']}" for item in report["steps"]],
        ]
        if report["error"]:
            summary.append(f"- Error: {report['error']}")
        summary.extend(
            [
                "",
                "## Artifacts",
                *[
                    f"- {name}: {digest}"
                    for name, digest in (report["artifact_hashes"] or {}).items()
                ],
            ]
        )
        summary.extend(
            [
                "",
                "## Commands",
                *[
                    f"- {item['name']}: exit_code={item['exit_code']} success={item['success']}"
                    for item in invoke.commands
                ],
            ]
        )
        (work / "summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print(f"release acceptance {report['status']}: {version}")
    print(f"summary: {relative(work / 'summary.md')}")
    require(report["status"] == "passed", "Release acceptance failed")
    print(f"GitHub Release upload directory: {report['final_release_dir']}")


def validate_report(report, version, commit):
    require(
        all(
            report.get(key) == value
            for key, value in {
                "schema_version": 1,
                "kind": "release_acceptance",
                "package_name": "meters-tool",
                "package_version": version,
                "target_release": version,
                "git_head": commit,
                "final_git_head": commit,
                "validation_mode": "release_acceptance_no_hardware",
                "status": "passed",
                "failed_step": None,
                "error": None,
                "checksum_validation": "passed",
                "standalone_cli_smoke": "passed",
                "launcher_self_test": "passed",
            }.items()
        ),
        "Acceptance report does not pass for this version and commit",
    )
    require(
        [(item["name"], item["status"], item["exit_code"]) for item in report["steps"]]
        == [(name, "PASS", 0) for name in STEPS],
        "Acceptance steps incomplete",
    )
    require(
        report.get("pytest", {}).get("status") == "PASS",
        "Acceptance report does not record a passing full test run",
    )
    hashes = report["artifact_hashes"]
    require(
        isinstance(hashes, dict) and set(hashes) == set(release_names(version)),
        "Missing accepted artifact hashes",
    )
    return hashes


def verify_accepted(directory, report_path, version, commit):
    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    hashes = validate_report(report, version, commit)
    return verify_assets(directory, version, accepted_hashes=hashes)


def stage(output_root, destination, version, commit):
    """Copy only the original artifacts of the single passed acceptance run."""
    root = output_path(output_root, TMP)
    reports = list(root.glob("*/*/report.json"))
    require(len(reports) == 1, "Expected exactly one acceptance report")
    report_path = output_path(reports[0], TMP)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    hashes = validate_report(report, version, commit)
    require(git("rev-parse", "HEAD") == commit, "Checkout commit mismatch")
    source = output_path(report["final_release_dir"], TMP)
    require(
        source == report_path.parent / "release" / version,
        "Wrong accepted release directory",
    )
    verify_assets(source, version, accepted_hashes=hashes)
    destination = output_path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    for name in release_names(version):
        shutil.copy2(source / name, destination / name)
    verify_assets(destination, version, accepted_hashes=hashes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    p = commands.add_parser("bundle", help="Build the shared Windows onedir bundle")
    p.add_argument("--dist-path", default="dist", type=Path)
    p.add_argument("--work-root", default="build", type=Path)
    p.add_argument("--source-root", type=Path)

    p = commands.add_parser("desktop", help="Build the Electron Desktop directory")
    p.add_argument("--source-root", type=Path)

    p = commands.add_parser(
        "release", aliases=["build"], help="Build the ordinary release artifacts"
    )
    p.add_argument("--release-root", default="release", type=Path)
    p.add_argument("--version")

    p = commands.add_parser("acceptance", help="Run formal release acceptance")
    p.add_argument("--output-root", default=".tmp_tests/release_acceptance", type=Path)
    p.add_argument("--target", default="keysight-34461a")
    p.add_argument("--release")
    p.add_argument("--resource")

    p = commands.add_parser("smoke", help="Smoke an already built bundle or release")
    folder = p.add_mutually_exclusive_group(required=True)
    folder.add_argument("--directory", type=Path)
    folder.add_argument("--bundle", type=Path)
    p.add_argument("--work", required=True, type=Path)
    p.add_argument("--basic", action="store_true")

    p = commands.add_parser("stage", help="Stage accepted artifacts for upload")
    p.add_argument("--output-root", required=True, type=Path)
    p.add_argument("--destination", required=True, type=Path)
    p.add_argument("--version", required=True)
    p.add_argument("--commit", required=True)

    p = commands.add_parser("verify-assets", help="Verify release artifact hashes")
    p.add_argument("--directory", required=True, type=Path)
    p.add_argument("--version", required=True)
    p.add_argument("--report", type=Path)
    p.add_argument("--commit")

    args = parser.parse_args(argv)
    if args.command == "bundle":
        windows()
        require_project_python()
        build_bundle(args.dist_path, args.work_root, args.source_root)
    elif args.command == "desktop":
        windows()
        require_project_python()
        build_desktop(args.source_root)
    elif args.command in {"release", "build"}:
        windows()
        require_project_python()
        build_release(args.release_root, args.version)
    elif args.command == "acceptance":
        acceptance(args.output_root, args.target, args.release, args.resource)
    elif args.command == "smoke":
        windows()
        version = version_of()
        work = output_path(args.work, TMP)
        work.mkdir(parents=True, exist_ok=False)
        invoke = Runner()
        if args.directory:
            smoke_release(
                output_path(args.directory),
                work,
                version,
                "keysight-34461a",
                None,
                invoke,
                basic=args.basic,
            )
        else:
            _, model, resource = resolve_target("keysight-34461a")
            smoke(
                output_path(args.bundle),
                work / "runtime",
                version,
                model,
                resource,
                invoke,
                invoke.env,
                basic=args.basic,
            )
    elif args.command == "stage":
        stage(args.output_root, args.destination, args.version, args.commit)
    elif args.report:
        require(args.commit, "A report requires an expected commit")
        verify_accepted(args.directory, args.report, args.version, args.commit)
    else:
        require(not args.commit, "A commit requires an acceptance report")
        verify_assets(args.directory, args.version)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CommandError as exc:
        print(f"Release tooling failed: {exc}", file=sys.stderr)
        raise SystemExit(exc.exit_code)
    except Exception as exc:
        print(f"Release tooling failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
