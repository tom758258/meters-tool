"""Select complete no-hardware test evidence for a release candidate."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import platform
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE = "meters-windows-no-hardware-v1"
FULL_JOB = "Release Acceptance validation"
FULL_STEP = "Full release test evidence"


class CiFailure(RuntimeError):
    """A known failed Tests run must not be hidden by Auto fallback."""


def ci_evidence(commit, get, repository):
    query = urllib.parse.urlencode({"head_sha": commit, "event": "push", "per_page": 100})
    response = get(f"/actions/workflows/tests.yml/runs?{query}")
    runs = response["workflow_runs"]
    complete = response.get("total_count", len(runs)) == len(runs)
    runs = [r for r in runs if r.get("head_sha") == commit and r.get("event") == "push"
            and r.get("head_branch") == "main"
            and (r.get("head_repository") or {}).get("full_name") == repository]
    if not runs:
        return None
    # The endpoint reports the latest attempt of each run. A newer
    # incomplete run cannot supersede an already observed failed run.
    runs.sort(key=lambda r: (r["run_number"], r["run_attempt"]), reverse=True)
    failure = next((r for r in runs if r.get("status") == "completed"
                    and r.get("conclusion") in {
                        "failure", "timed_out", "startup_failure", "action_required",
                    }), None)

    def unavailable():
        if failure is not None:
            raise CiFailure(f"Tests CI failed for {commit} (run {failure['id']})")
        return None

    if not complete:
        return unavailable()
    run = runs[0]
    if failure is not None:
        # Only a later, complete successful evidence run can clear a failure.
        newer = runs[:runs.index(failure)]
        run = next((r for r in newer if r.get("status") == "completed"
                    and r.get("conclusion") == "success"), None)
        if run is None:
            return unavailable()
    if run.get("status") != "completed" or run.get("conclusion") != "success":
        return unavailable()
    try:
        jobs = get(f"/actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page=100")
        if jobs["total_count"] != len(jobs["jobs"]):
            return unavailable()
        matches = [job for job in jobs["jobs"] if job.get("name") == FULL_JOB]
        if len(matches) != 1:
            return unavailable()
        job = matches[0]
        if job.get("status") != "completed" or job.get("conclusion") != "success":
            return unavailable()
        steps = [step for step in job.get("steps", []) if step.get("name") == FULL_STEP]
        if (len(steps) != 1 or steps[0].get("status") != "completed"
                or steps[0].get("conclusion") != "success"):
            return unavailable()
        candidate = {"commit": commit, "profile": PROFILE, "source": "github", "status": "passed",
                     "repository": repository, "run_id": run["id"],
                     "run_attempt": run["run_attempt"], "job_id": job["id"]}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return unavailable()
    if not valid_evidence(candidate, commit, "Auto", repository=repository):
        return unavailable()
    return candidate


def github_evidence(commit):
    token = os.environ.get("METERS_RELEASE_CI_TOKEN")
    repository = os.environ.get("GITHUB_REPOSITORY")
    if not token or not repository or os.environ.get("GITHUB_SHA") != commit:
        return None

    def get(path):
        url = "https://api.github.com/repos/" + repository + path
        request = urllib.request.Request(url, headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        })
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.load(response)

    try:
        return ci_evidence(commit, get, repository)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        # Unavailable or incomplete evidence is not a pass. Do not log tokens
        # or raw API responses. A known CI failure is not caught here.
        return None


def environment_key(root=ROOT):
    # Bind local reuse to the current locked project and installed toolchain.
    # Only the digest is recorded, never the private local environment.
    payload = {
        "python": sys.version,
        "executable": str(Path(sys.executable).resolve()),
        "platform": platform.platform(),
        "packages": sorted((d.metadata["Name"], d.version)
                           for d in importlib.metadata.distributions()
                           if d.metadata["Name"]),
        "lock": hashlib.sha256((root / "uv.lock").read_bytes()).hexdigest(),
        "node": subprocess.check_output(["node", "--version"], text=True).strip(),
        "npm": subprocess.check_output(
            ["npm.cmd" if os.name == "nt" else "npm", "--version"], text=True
        ).strip(),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def valid_evidence(value, commit, mode, *, repository=None):
    if not isinstance(value, dict) or mode not in {"Auto", "Full"}:
        return False
    if any(value.get(k) != v for k, v in {
        "commit": commit, "profile": PROFILE, "status": "passed",
    }.items()):
        return False
    source = value.get("source")
    if source == "github":
        return mode == "Auto" and bool(repository) and value.get("repository") == repository and all(
            type(value.get(key)) is int and value[key] > 0
            for key in ("run_id", "run_attempt", "job_id")
        )
    environment = value.get("environment")
    return (source == "local" and isinstance(environment, str)
            and re.fullmatch(r"[0-9a-f]{64}", environment) is not None)


def select_evidence(commit, mode, cache, run_tests, *, actions, get_ci=github_evidence,
                    fingerprint=environment_key):
    if mode not in {"Auto", "Full"}:
        raise ValueError("Unknown test mode")
    if actions and mode == "Auto":
        candidate = get_ci(commit)
        if valid_evidence(candidate, commit, mode, repository=os.environ.get("GITHUB_REPOSITORY")):
            return candidate

    key = fingerprint()
    if not actions and mode == "Auto" and not cache.is_symlink():
        try:
            candidate = json.loads(cache.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            candidate = None
        if (valid_evidence(candidate, commit, mode) and candidate["source"] == "local"
                and candidate["environment"] == key):
            return candidate

    # A failed fresh test must not leave an old local pass eligible for reuse.
    if not actions:
        cache.unlink(missing_ok=True)
    run_tests()
    if fingerprint() != key:
        raise RuntimeError("Test environment changed during validation")
    candidate = {"commit": commit, "profile": PROFILE, "source": "local",
                 "status": "passed", "environment": key}
    if not actions:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(candidate, indent=2) + "\n", encoding="utf-8")
    return candidate
