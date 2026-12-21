from __future__ import annotations

import json
import os
import queue
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_ROOTS = [
    REPO_ROOT / "src",
]


def unused_tcp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    existing = env.get("PYTHONPATH")
    src_path = os.pathsep.join(str(path) for path in SRC_ROOTS)
    env["PYTHONPATH"] = src_path if not existing else f"{src_path}{os.pathsep}{existing}"
    return env


def run_client(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "meters_tool_cli", *args],
        cwd=REPO_ROOT,
        env=subprocess_env(),
        text=True,
        capture_output=True,
        check=False,
        timeout=10,
    )


def start_stdout_reader(process: subprocess.Popen[str]) -> queue.Queue[str]:
    lines: queue.Queue[str] = queue.Queue()

    def read_lines() -> None:
        assert process.stdout is not None
        for line in process.stdout:
            lines.put(line)

    threading.Thread(target=read_lines, daemon=True).start()
    return lines


def read_event_until(lines: queue.Queue[str], event_name: str, timeout_s: float = 15.0) -> dict:
    deadline = time.monotonic() + timeout_s
    last_line = ""
    while time.monotonic() < deadline:
        try:
            line = lines.get(timeout=0.25)
        except queue.Empty:
            continue
        last_line = line
        payload = json.loads(line)
        if payload.get("event") == event_name:
            return payload
    raise AssertionError(f"timed out waiting for {event_name}; last line: {last_line!r}")


@pytest.mark.parametrize("mode", ["software", "immediate"])
def test_piped_jsonl_unbounded_simulation_stops_on_request(mode):
    env = subprocess_env()
    env.pop("PYTHONUNBUFFERED", None)
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "meters_tool_cli",
            "start-trigger-record",
            "--resource",
            "SIM::34461A",
            "--simulate",
            "--measurement",
            "voltage-dc",
            "--trigger-mode",
            mode,
            "--status-format",
            "jsonl",
            "--sw-trigger-port",
            "0",
            "--no-csv",
        ],
        cwd=REPO_ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    lines = start_stdout_reader(process)

    try:
        ready = read_event_until(lines, "ready", timeout_s=10.0)
        assert process.poll() is None
        assert ready["event"] == "ready"
        assert ready["schema_version"] == 3
        assert ready["service"] == "keysight-meter"
        assert ready["run_id"]
        for key in ("status_url", "command_url", "stop_url"):
            assert ready[key]

        if mode == "software":
            trigger = run_client("send-command", "--port", str(ready["port"]), "--json")
            assert trigger.returncode == 0, trigger.stderr + trigger.stdout
            assert json.loads(trigger.stdout)["status"] == "accepted"

        target = 1 if mode == "software" else 1001
        deadline = time.monotonic() + 15.0
        for _ in range(target):
            sample = read_event_until(
                lines, "sample", timeout_s=max(0.0, deadline - time.monotonic())
            )
        assert sample["run_id"] == ready["run_id"]
        assert sample["captured"] >= target
        assert process.poll() is None

        request = urllib.request.Request(ready["stop_url"], method="POST")
        with urllib.request.urlopen(request, timeout=5) as response:
            assert response.status == 202
        summary = read_event_until(lines, "summary")
        assert summary["run_id"] == ready["run_id"]
        assert summary["captured"] >= target
        assert summary["errors"] == 0
        assert summary["ok"] is True
        assert summary["stop_reason"] == "stop_requested"
        assert process.wait(timeout=10) == 0
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def test_simulator_worker_subprocess_control_plane(tmp_path: Path):
    port = unused_tcp_port()
    csv_path = tmp_path / "samples.csv"
    process = subprocess.Popen(
        [
            sys.executable,
            "-u",
            "-m",
            "meters_tool_cli",
            "start-trigger-record",
            "--resource",
            "SIM::34461A",
            "--simulate",
            "--trigger-mode",
            "software",
            "--max-samples",
            "1",
            "--status-format",
            "jsonl",
            "--sw-trigger-port",
            str(port),
            "--csv",
            str(csv_path),
        ],
        cwd=REPO_ROOT,
        env=subprocess_env(),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    lines = start_stdout_reader(process)

    try:
        ready = read_event_until(lines, "ready")
        assert ready["port"] == port
        assert ready["run_id"]

        wait_ready = run_client("wait-ready", "--port", str(port), "--json")
        assert wait_ready.returncode == 0, wait_ready.stderr + wait_ready.stdout
        wait_ready_event = json.loads(wait_ready.stdout)
        assert wait_ready_event["event"] == "wait-ready"
        assert wait_ready_event["run_id"] == ready["run_id"]
        assert wait_ready_event["reachable"] is True

        status = run_client("status", "--port", str(port), "--json")
        assert status.returncode == 0, status.stderr + status.stdout
        status_event = json.loads(status.stdout)
        assert status_event["event"] == "status"
        assert status_event["run_id"] == ready["run_id"]
        assert status_event["reachable"] is True

        trigger = run_client("send-command", "--port", str(port), "--json")
        assert trigger.returncode == 0, trigger.stderr + trigger.stdout
        trigger_event = json.loads(trigger.stdout)
        assert trigger_event["event"] == "send-command"
        assert trigger_event["status"] == "accepted"

        summary = read_event_until(lines, "summary")
        assert summary["captured"] == 1
        assert summary["errors"] == 0
        assert summary["ok"] is True
        assert summary["stop_reason"] == "max_samples_reached"
        assert process.wait(timeout=10) == 0
    finally:
        if process.poll() is None:
            run_client("stop", "--port", str(port), "--json")
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


def test_worker_serve_death_after_grace_exits_bounded(tmp_path: Path):
    # Regression: the HTTP serving loop dying after the startup grace
    # window hung cleanup forever (SIGTERM could not end the process).
    wrapper = tmp_path / "dying_serve_wrapper.py"
    wrapper.write_text(
        "import time\n"
        "from meters_tool_core.trigger import _SoftwareTriggerHttpServer\n"
        "def dying_serve(self, poll_interval=0.5):\n"
        "    time.sleep(0.5)\n"
        "    raise RuntimeError('injected serve death')\n"
        "_SoftwareTriggerHttpServer.serve_forever = dying_serve\n"
        "from meters_tool_cli.cli import main\n"
        "raise SystemExit(main())\n",
        encoding="utf-8",
    )
    csv_path = tmp_path / "serve-death.csv"
    process = subprocess.Popen(
        [
            sys.executable,
            "-u",
            str(wrapper),
            "start-trigger-record",
            "--resource",
            "SIM::34461A",
            "--simulate",
            "--trigger-mode",
            "software",
            "--max-samples",
            "1",
            "--status-format",
            "jsonl",
            "--sw-trigger-port",
            "0",
            "--csv",
            str(csv_path),
        ],
        cwd=REPO_ROOT,
        env=subprocess_env(),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        stdout, stderr = process.communicate(timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
        raise AssertionError("worker hung after serve death") from None
    assert process.returncode == 3, (stdout, stderr)
    assert "Traceback" not in stderr
    events = [json.loads(line) for line in stdout.splitlines() if line.strip()]
    ready = next(event for event in events if event["event"] == "ready")
    error = next(event for event in events if event["event"] == "error")
    summary = next(event for event in events if event["event"] == "summary")
    assert error["run_id"] == ready["run_id"] == summary["run_id"]
    assert error["error"]["code"] == "control_plane_failed"
    assert "RuntimeError" in error["message"]
    assert "injected serve death" not in error["message"]
    assert summary["ok"] is False
    assert summary["exit_code"] == 3
    assert csv_path.exists()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", ready["port"]))


def test_worker_instrument_close_failure_exits_bounded(tmp_path: Path):
    # Regression: instrument close() raising in final cleanup skipped
    # cleanup_release_to_local, HTTP stop, and controls uninstall,
    # and exited 1 with a traceback after an ok summary.
    wrapper = tmp_path / "close_failing_wrapper.py"
    wrapper.write_text(
        "from meters_tool_core.simulator import SimulatedVisaInstrument\n"
        "def failing_close(self):\n"
        "    raise RuntimeError('injected close failure')\n"
        "SimulatedVisaInstrument.close = failing_close\n"
        "from meters_tool_cli.cli import main\n"
        "raise SystemExit(main())\n",
        encoding="utf-8",
    )
    csv_path = tmp_path / "close-failure.csv"
    process = subprocess.Popen(
        [
            sys.executable,
            "-u",
            str(wrapper),
            "start-trigger-record",
            "--resource",
            "SIM::34461A",
            "--simulate",
            "--trigger-mode",
            "immediate",
            "--max-samples",
            "1",
            "--status-format",
            "jsonl",
            "--sw-trigger-port",
            "0",
            "--csv",
            str(csv_path),
        ],
        cwd=REPO_ROOT,
        env=subprocess_env(),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        stdout, stderr = process.communicate(timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
        raise AssertionError("worker hung after close failure") from None
    assert process.returncode == 3, (stdout, stderr)
    assert "Traceback" not in stderr
    events = [json.loads(line) for line in stdout.splitlines() if line.strip()]
    ready = next(event for event in events if event["event"] == "ready")
    summary = next(event for event in events if event["event"] == "summary")
    assert summary["run_id"] == ready["run_id"]
    messages = [event["message"] for event in events if event["event"] == "message"]
    assert any(
        message.startswith("cleanup failed: instrument close failed")
        for message in messages
    )
    # Steps after the failing close still ran.
    assert any(
        message.startswith("cleanup_release_to_local:") for message in messages
    )
    assert "software trigger server stopped" in messages
    assert csv_path.exists()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", ready["port"]))


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signal semantics")
@pytest.mark.parametrize("signal_name", ["SIGTERM", "SIGINT"])
def test_worker_signal_while_waiting_exits_bounded(tmp_path: Path, signal_name: str):
    import signal as signal_module

    process = subprocess.Popen(
        [
            sys.executable,
            "-u",
            "-m",
            "meters_tool_cli",
            "start-trigger-record",
            "--resource",
            "SIM::34461A",
            "--simulate",
            "--trigger-mode",
            "software",
            "--max-samples",
            "1",
            "--status-format",
            "jsonl",
            "--sw-trigger-port",
            "0",
            "--csv",
            str(tmp_path / "signal.csv"),
        ],
        cwd=REPO_ROOT,
        env=subprocess_env(),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    lines = start_stdout_reader(process)
    try:
        read_event_until(lines, "ready")
        process.send_signal(getattr(signal_module, signal_name))
        returncode = process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        raise AssertionError("worker hung after signal") from None
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    stderr = process.stderr.read() if process.stderr is not None else ""
    assert returncode == 0, stderr
    assert "Traceback" not in stderr


def test_worker_fixed_port_in_use_reports_startup_failure(tmp_path: Path):
    occupier = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    occupier.bind(("127.0.0.1", 0))
    occupier.listen(1)
    port = int(occupier.getsockname()[1])
    csv_path = tmp_path / "samples.csv"
    try:
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "meters_tool_cli",
                "start-trigger-record",
                "--resource",
                "SIM::34461A",
                "--simulate",
                "--trigger-mode",
                "immediate",
                "--max-samples",
                "1",
                "--status-format",
                "jsonl",
                "--sw-trigger-port",
                str(port),
                "--csv",
                str(csv_path),
            ],
            cwd=REPO_ROOT,
            env=subprocess_env(),
            text=True,
            capture_output=True,
            check=False,
            timeout=15,
        )
        # The process that already owned the port is unaffected.
        occupier.settimeout(0.2)
        with pytest.raises((TimeoutError, socket.timeout)):
            occupier.accept()
    finally:
        occupier.close()

    assert completed.returncode == 3, completed.stdout + completed.stderr
    assert "Traceback" not in completed.stderr
    events = [json.loads(line) for line in completed.stdout.splitlines() if line.strip()]
    errors = [event for event in events if event["event"] == "error"]
    summaries = [event for event in events if event["event"] == "summary"]
    assert len(errors) == 1
    assert len(summaries) == 1
    assert errors[0]["schema_version"] == 3
    assert errors[0]["run_id"] == summaries[0]["run_id"]
    assert summaries[0]["ok"] is False
    assert summaries[0]["exit_code"] == 3
    assert not [event for event in events if event["event"] in {"ready", "sample"}]
    assert not csv_path.exists()


@pytest.mark.parametrize(
    "extra_args",
    [
        ["--trigger-mode", "immediate", "--status-format", "jsonl"],
        ["--trigger-mode", "immediate", "--streaming", "--json"],
        [
            "--trigger-mode",
            "immediate-custom",
            "--trigger-count-infinite",
            "--sample-count",
            "10",
            "--allow-buffer-overflow-risk",
            "--status-format",
            "jsonl",
        ],
        ["--trigger-mode", "immediate", "--status-format", "text"],
    ],
)
def test_worker_broken_stdout_pipe_stops_and_cleans_up(extra_args, tmp_path: Path):
    csv_path = tmp_path / "samples.csv"
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "meters_tool_cli",
            "start-trigger-record",
            "--resource",
            "SIM::34461A",
            "--simulate",
            "--measurement",
            "voltage-dc",
            "--sw-trigger-port",
            "0",
            "--csv",
            str(csv_path),
            *extra_args,
        ],
        cwd=REPO_ROOT,
        env=subprocess_env(),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert process.stdout is not None
    assert process.stderr is not None
    ready_port = None
    try:
        if "--status-format" in extra_args and "text" in extra_args:
            # Text mode has no ready event; give startup a moment, then
            # close the pipe while acquisition is running.
            time.sleep(1.0)
            assert process.poll() is None
        else:
            ready = None
            sample_seen = False
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline and not sample_seen:
                line = process.stdout.readline()
                if not line:
                    break
                payload = json.loads(line)
                if payload.get("event") == "ready":
                    ready = payload
                elif payload.get("event") == "sample":
                    sample_seen = True
            assert ready is not None
            assert sample_seen
            ready_port = ready["port"]
        process.stdout.close()
        returncode = process.wait(timeout=15)
        stderr = process.stderr.read()
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)

    assert returncode == 3, stderr
    assert "stdout output failed" in stderr
    assert "Traceback" not in stderr
    # CSV was closed cleanly and remains readable.
    assert csv_path.exists()
    assert csv_path.read_text(encoding="utf-8").strip()
    if ready_port is not None:
        # The HTTP control port is reusable after exit.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", ready_port))


@pytest.mark.parametrize(
    "args",
    [
        [
            "start-trigger-record",
            "--resource",
            "SIM::34461A",
            "--simulate",
            "--trigger-mode",
            "immediate",
            "--status-format",
            "jsonl",
            "--sw-trigger-port",
            "0",
            "--no-csv",
        ],
        ["list-resources", "--json", "--visa-library", "/nonexistent/libvisa.so"],
    ],
)
def test_closed_stdout_before_start_exits_3_without_traceback(args):
    read_fd, write_fd = os.pipe()
    os.close(read_fd)
    process = subprocess.Popen(
        [sys.executable, "-m", "meters_tool_cli", *args],
        cwd=REPO_ROOT,
        env=subprocess_env(),
        stdout=write_fd,
        stderr=subprocess.PIPE,
        text=True,
    )
    os.close(write_fd)
    try:
        stderr = process.stderr.read() if process.stderr else ""
        returncode = process.wait(timeout=15)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
    assert returncode == 3, stderr
    assert "Traceback" not in stderr


def _closed_pipe_write_fd() -> int:
    read_fd, write_fd = os.pipe()
    os.close(read_fd)
    return write_fd


@pytest.mark.parametrize(
    "args",
    [
        ["capabilities", "--json"],
        ["list-resources", "--json", "--visa-library", "/nonexistent/libvisa.so"],
        [
            "start-trigger-record",
            "--resource",
            "SIM::34461A",
            "--simulate",
            "--trigger-mode",
            "immediate",
            "--status-format",
            "jsonl",
            "--sw-trigger-port",
            "0",
            "--no-csv",
            "--max-samples",
            "5",
        ],
    ],
)
def test_both_pipes_closed_before_start_exits_3_not_120(args):
    # Regression: when stderr is closed together with stdout, the
    # buffered diagnostic remainder must not turn the exit code
    # into 120 during interpreter shutdown.
    stdout_fd = _closed_pipe_write_fd()
    stderr_fd = _closed_pipe_write_fd()
    process = subprocess.Popen(
        [sys.executable, "-m", "meters_tool_cli", *args],
        cwd=REPO_ROOT,
        env=subprocess_env(),
        stdout=stdout_fd,
        stderr=stderr_fd,
        text=True,
    )
    os.close(stdout_fd)
    os.close(stderr_fd)
    try:
        returncode = process.wait(timeout=15)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
    assert returncode == 3


def test_closed_stderr_alone_preserves_success_and_stdout():
    # Stderr is diagnostic only: losing it must not fail a command
    # whose stdout contract output was delivered.
    stderr_fd = _closed_pipe_write_fd()
    process = subprocess.Popen(
        [sys.executable, "-m", "meters_tool_cli", "capabilities", "--json"],
        cwd=REPO_ROOT,
        env=subprocess_env(),
        stdout=subprocess.PIPE,
        stderr=stderr_fd,
        text=True,
    )
    os.close(stderr_fd)
    try:
        stdout = process.stdout.read() if process.stdout else ""
        returncode = process.wait(timeout=15)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
    assert returncode == 0
    assert json.loads(stdout)["event"] == "capabilities"


def test_closed_stderr_alone_preserves_error_code_and_stdout():
    stderr_fd = _closed_pipe_write_fd()
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "meters_tool_cli",
            "list-resources",
            "--json",
            "--visa-library",
            "/nonexistent/libvisa.so",
        ],
        cwd=REPO_ROOT,
        env=subprocess_env(),
        stdout=subprocess.PIPE,
        stderr=stderr_fd,
        text=True,
    )
    os.close(stderr_fd)
    try:
        stdout = process.stdout.read() if process.stdout else ""
        returncode = process.wait(timeout=15)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
    assert returncode == 3
    assert json.loads(stdout)["event"] == "error"


@pytest.mark.skipif(not Path("/dev/full").exists(), reason="requires /dev/full")
def test_stdout_to_full_device_exits_3_without_traceback():
    with Path("/dev/full").open("wb") as full:
        process = subprocess.Popen(
            [sys.executable, "-m", "meters_tool_cli", "capabilities", "--json"],
            cwd=REPO_ROOT,
            env=subprocess_env(),
            stdout=full,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            stderr = process.stderr.read() if process.stderr else ""
            returncode = process.wait(timeout=15)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
    assert returncode == 3, stderr
    assert "stdout output failed" in stderr
    assert "Traceback" not in stderr


def test_both_pipes_closed_mid_run_stops_and_cleans_up(tmp_path: Path):
    csv_path = tmp_path / "samples.csv"
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "meters_tool_cli",
            "start-trigger-record",
            "--resource",
            "SIM::34461A",
            "--simulate",
            "--measurement",
            "voltage-dc",
            "--sw-trigger-port",
            "0",
            "--csv",
            str(csv_path),
            "--trigger-mode",
            "immediate",
            "--status-format",
            "jsonl",
        ],
        cwd=REPO_ROOT,
        env=subprocess_env(),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert process.stdout is not None
    assert process.stderr is not None
    ready_port = None
    try:
        deadline = time.monotonic() + 10.0
        sample_seen = False
        while time.monotonic() < deadline and not sample_seen:
            line = process.stdout.readline()
            if not line:
                break
            payload = json.loads(line)
            if payload.get("event") == "ready":
                ready_port = payload["port"]
            elif payload.get("event") == "sample":
                sample_seen = True
        assert ready_port is not None
        assert sample_seen
        process.stderr.close()
        process.stdout.close()
        returncode = process.wait(timeout=15)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)

    assert returncode == 3
    assert csv_path.exists()
    assert csv_path.read_text(encoding="utf-8").strip()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", ready_port))


def test_stdout_closed_while_waiting_trigger_stops_and_cleans_up(tmp_path: Path):
    # No output is written while waiting for a software trigger, so
    # pipe closure must be detected without waiting for the next
    # write, and without any trigger or stop request.
    csv_path = tmp_path / "samples.csv"
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "meters_tool_cli",
            "start-trigger-record",
            "--resource",
            "SIM::34461A",
            "--simulate",
            "--measurement",
            "voltage-dc",
            "--sw-trigger-port",
            "0",
            "--csv",
            str(csv_path),
            "--trigger-mode",
            "software",
            "--status-format",
            "jsonl",
        ],
        cwd=REPO_ROOT,
        env=subprocess_env(),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert process.stdout is not None
    assert process.stderr is not None
    ready_port = None
    try:
        deadline = time.monotonic() + 10.0
        waiting = False
        while time.monotonic() < deadline and not waiting:
            line = process.stdout.readline()
            if not line:
                break
            payload = json.loads(line)
            if payload.get("event") == "ready":
                ready_port = payload["port"]
            if "waiting trigger" in str(payload.get("message", "")):
                waiting = True
        assert ready_port is not None
        assert waiting
        process.stdout.close()
        returncode = process.wait(timeout=15)
        stderr = process.stderr.read()
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)

    assert returncode == 3, stderr
    assert "stdout output failed" in stderr
    assert "Traceback" not in stderr
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", ready_port))


def test_shared_stdout_stderr_pipe_closed_mid_run_exits_3(tmp_path: Path):
    # Stdout and stderr on the same OS pipe: closing the reader must
    # still stop acquisition, clean up, and exit 3, never 120.
    csv_path = tmp_path / "samples.csv"
    read_fd, write_fd = os.pipe()
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "meters_tool_cli",
            "start-trigger-record",
            "--resource",
            "SIM::34461A",
            "--simulate",
            "--measurement",
            "voltage-dc",
            "--sw-trigger-port",
            "0",
            "--csv",
            str(csv_path),
            "--trigger-mode",
            "immediate",
            "--status-format",
            "jsonl",
        ],
        cwd=REPO_ROOT,
        env=subprocess_env(),
        stdout=write_fd,
        stderr=write_fd,
        text=True,
    )
    os.close(write_fd)
    try:
        sample_seen = False
        with os.fdopen(read_fd, "r") as reader:
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline:
                line = reader.readline()
                if not line:
                    break
                if json.loads(line).get("event") == "sample":
                    sample_seen = True
                    break
        assert sample_seen
        returncode = process.wait(timeout=15)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
    assert returncode == 3
    assert csv_path.exists()
    assert csv_path.read_text(encoding="utf-8").strip()
