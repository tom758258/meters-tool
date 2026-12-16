"""Representative subprocess smoke tests of the actual Windows runtime."""

from __future__ import annotations

import csv
import json
import queue
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def read_json_lines(text):
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def csv_has_data(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return len(list(csv.reader(stream))) >= 2


@contextmanager
def process_events(args, work, label, env):
    events = queue.Queue()
    with (work / f"{label}.stderr.txt").open("w", encoding="utf-8") as stderr:
        process = subprocess.Popen(
            [str(arg) for arg in args], cwd=work, env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr,
            text=True, encoding="utf-8", errors="replace",
        )

        def reader():
            with (work / f"{label}.stdout.txt").open("w", encoding="utf-8") as log:
                for line in process.stdout:
                    log.write(line)
                    log.flush()
                    events.put(line)
            events.put(None)

        thread = threading.Thread(target=reader, daemon=True)
        thread.start()

        def event(name, timeout=30):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                try:
                    line = events.get(timeout=max(0.01, deadline - time.monotonic()))
                except queue.Empty:
                    break
                if line is None:
                    break
                payload = json.loads(line)
                if payload.get("event") == name:
                    return payload
                if payload.get("event") in {"error", "shutdown_incomplete"}:
                    raise RuntimeError(f"{label} reported an error")
            raise RuntimeError(f"{label} did not emit {name}")

        try:
            yield process, event
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
            thread.join(timeout=5)
            process.stdin.close()
            process.stdout.close()


def local_url(url):
    parsed = urllib.parse.urlsplit(url)
    require(parsed.scheme == "http" and parsed.hostname == "127.0.0.1"
            and parsed.port and not parsed.username and not parsed.password,
            "Expected a loopback HTTP URL")
    return url


def request(url, payload=None, *, raw=False):
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        local_url(url), data=body,
        headers={"Content-Type": "application/json"} if body is not None else {},
    )
    # No ambient HTTP proxy or redirects for local subprocess control.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(req, timeout=5) as response:
        data = response.read()
        return data if raw else json.loads(data)


def worker_smoke(cli, work, model, resource, invoke, env):
    args = [
        cli, "start-trigger-record", "--resource", resource, "--model", model,
        "--simulate", "--measurement", "current-dc", "--trigger-mode", "software",
        "--status-format", "jsonl", "--sw-trigger-port", "0", "--no-csv",
    ]
    with process_events(args, work, "worker", env) as (process, event):
        ready = event("ready")
        run_id = ready.get("run_id")
        require(ready.get("schema_version") == 3 and run_id, "Worker ready contract")
        port = str(ready["port"])
        require(0 < int(port) <= 65535, "Invalid Worker port")
        status = json.loads(invoke("worker_status", cli, "status", "--port", port, "--json",
                                   cwd=work))
        require(status.get("reachable") and status.get("run_id") == run_id,
                "Worker status correlation")
        trigger = json.loads(invoke("worker_trigger", cli, "send-command", "--port", port,
                                    "--json", cwd=work))
        require(trigger.get("status") == "accepted", "Worker command was not accepted")
        require(event("sample").get("run_id") == run_id, "Worker sample correlation")
        invoke("worker_stop", cli, "stop", "--port", port, "--json", cwd=work)
        summary = event("summary")
        require(summary.get("run_id") == run_id and summary.get("captured", 0) >= 1
                and summary.get("errors") == 0 and summary.get("ok") is True
                and summary.get("stop_reason") == "stop_requested", "Worker final summary")
        require(process.wait(timeout=30) == 0, "Worker did not exit successfully")


def host_smoke(host, work, model, resource, env):
    with process_events([host], work, "host", env) as (process, event):
        url = local_url(event("ready")["url"]).rstrip("/")
        require(request(url + "/api/capabilities")["app"]["name"] == "meters-tool-webui",
                "Desktop Host capabilities")
        require(bool(request(url + "/", raw=True)), "Desktop Host static resources")
        path = work / "host-simulator.csv"
        request(url + "/api/runs", {
            "resource": resource, "instrument_model": model, "simulate": True,
            "trigger_mode": "immediate", "max_samples": 1, "csv": str(path),
        })
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            status = request(url + "/api/runs/current")
            if not status["active"]:
                break
            time.sleep(0.1)
        require(not status["active"] and status["captured"] == 1 and status["errors"] == 0
                and csv_has_data(path), "Desktop Host simulation did not complete")
        # Meters does not define stdin EOF as a shutdown command.
        process.stdin.write('{"command":"shutdown"}\n')
        process.stdin.flush()
        require(process.wait(timeout=30) == 0, "Desktop Host shutdown failed")


@contextmanager
def smoke_result(report, label, field=None, *, complete=True):
    try:
        yield
    except Exception:
        if report is not None:
            if field:
                report[field] = "failed"
            report["error"] = f"{label} failed; see local logs."
        raise
    else:
        if report is not None and field and complete:
            report[field] = "passed"


def smoke(bundle, work, version, model, resource, invoke, env, *, basic=False, report=None):
    require(resource == f"SIM::{model}", "Only the matching simulator resource is allowed")
    work.mkdir(parents=True, exist_ok=False)
    cli = bundle / "meters-tool.exe"
    launcher = bundle / "meters-tool-webui-launcher.exe"
    host = bundle / "meters-tool-webui-host.exe"
    for path in (cli, launcher, host):
        require(path.is_file(), f"Missing {path.name}")
    # The CLI result is complete only after its final required check.
    with smoke_result(report, "Packaged CLI smoke", "standalone_cli_smoke", complete=basic):
        require(invoke("standalone_cli_version", cli, "--version", cwd=work).strip()
                == f"meters-tool {version}", "Packaged CLI version mismatch")
        invoke("standalone_cli_help", cli, "--help", cwd=work)
        invoke("standalone_cli_user_guide", sys.executable, ROOT / "scripts/smoke_cli_user_guide.py",
               "--exe", cli, "--help-root", bundle / "_internal/meters_tool_cli/help",
               "--language-option=--lang", cwd=work)
    with smoke_result(report, "Packaged WebUI assets"):
        for relative in ("index.html", "styles.css", "app.js", "help/webui.html",
                         "help/webui.zh-TW.html", "help/supported-models.html",
                         "help/supported-models.zh-TW.html", "help/help.css"):
            require((bundle / "_internal/meters_tool_webui/static" / relative).is_file(),
                    f"Missing packaged WebUI asset: {relative}")
    with smoke_result(report, "Launcher self-test", "launcher_self_test"):
        invoke("launcher_self_test", launcher, "--self-test", cwd=work)
    if basic:
        return
    with smoke_result(report, "Packaged CLI smoke", "standalone_cli_smoke"):
        manifest = read_json_lines(invoke("standalone_cli_manifest", cli, "manifest", "--json",
                                          cwd=work))
        require(len(manifest) == 1, "Expected one manifest JSON object")
        data = manifest[0]
        require(data.get("event") == "tool_manifest" and data.get("schema_version") == 2
                and data.get("tool_id") == "meters" and data.get("tool_version") == version
                and data["worker_protocol"].get("compatibility_policy") == "v3-only"
                and data["worker_protocol"].get("schema_versions") == [3], "Manifest mismatch")
        path = work / "standalone-cli.csv"
        events = read_json_lines(invoke(
            "standalone_cli_simulator", cli, "start-trigger-record", "--resource", resource,
            "--model", model, "--measurement", "current-dc", "--trigger-mode", "immediate",
            "--max-samples", "1", "--simulate", "--sw-trigger-port", "0", "--csv", path,
            "--status-format", "jsonl", cwd=work,
        ))
        summaries = [item for item in events if item.get("event") == "summary"]
        require(summaries and summaries[-1]["captured"] == 1 and summaries[-1]["errors"] == 0
                and csv_has_data(path), "Packaged CLI simulation failed")
    with smoke_result(report, "Packaged Worker smoke"):
        worker_smoke(cli, work, model, resource, invoke, env)
    with smoke_result(report, "Packaged Host smoke"):
        host_smoke(host, work, model, resource, env)
