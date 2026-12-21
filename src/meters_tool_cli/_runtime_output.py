from __future__ import annotations

import errno
import json
import os
import select
import sys
import threading
from datetime import datetime, timezone

from meters_tool_core import StartPlan, StartRunEvent
from meters_tool_core.command import common_error

from ._constants import CLI_EVENT_SCHEMA_VERSION, WORKER_SCHEMA_VERSION


def is_output_pipe_error(exc: BaseException) -> bool:
    """Whether a stdout/stderr write could not be delivered.

    POSIX raises BrokenPipeError (EPIPE) for a closed pipe; on Windows
    a closed pipe surfaces from the C runtime as OSError with EINVAL
    instead. ENOSPC (for example stdout redirected to a full device)
    is the same delivery failure at the output boundary. This check
    is only applied to writes to stdout/stderr themselves, never to
    file writes such as CSV output.
    """
    return isinstance(exc, OSError) and exc.errno in (
        errno.EPIPE,
        errno.EINVAL,
        errno.ENOSPC,
    )


class StdoutOutputError(OSError):
    """Stdout delivery failed at a direct-print command boundary."""


def redirect_stream_to_devnull(stream) -> None:  # noqa: ANN001
    # Point the stream's file descriptor at devnull so buffered
    # remainder flushes harmlessly instead of turning the exit code
    # into 120 during interpreter shutdown.
    try:
        devnull_fd = os.open(os.devnull, os.O_WRONLY)
        try:
            os.dup2(devnull_fd, stream.fileno())
        finally:
            os.close(devnull_fd)
    except (OSError, ValueError):
        pass


def flush_output_stream(stream) -> OSError | None:  # noqa: ANN001
    """Flush one output stream; on delivery failure redirect it.

    Returns the delivery error, or None when the flush succeeded.
    Other OSError kinds propagate unchanged.
    """
    try:
        stream.flush()
    except OSError as exc:
        if not is_output_pipe_error(exc):
            raise
        redirect_stream_to_devnull(stream)
        return exc
    return None


def write_stdout_line(text: str = "") -> None:
    """Write one stdout line for commands that print directly.

    Stdout is the contract channel: a delivery failure redirects the
    descriptor and raises StdoutOutputError so the process boundary
    can report a runtime failure (exit 3) instead of a traceback or
    an exit-code-120 shutdown flush.
    """
    try:
        print(text)
        sys.stdout.flush()
    except OSError as exc:
        if not is_output_pipe_error(exc):
            raise
        redirect_stream_to_devnull(sys.stdout)
        raise StdoutOutputError(exc.errno, exc.strerror or str(exc)) from exc


def write_stderr_line(text: str) -> bool:
    """Best-effort stderr diagnostic; never changes the outcome.

    Stderr is the diagnostic channel: if it cannot be delivered the
    descriptor is redirected to devnull (so the buffered remainder
    cannot turn the exit code into 120) and the caller keeps its own
    result, whether that is success or an already-decided error code.
    """
    try:
        print(text, file=sys.stderr, flush=True)
    except OSError:
        redirect_stream_to_devnull(sys.stderr)
        return False
    return True


def _windows_stdout_pipe_broken(fd: int) -> bool:
    """Whether a Windows stdout pipe has lost its reader.

    Windows has no select.poll for pipes, PeekNamedPipe only works
    on the read end, and a zero-byte os.write does not surface the
    broken pipe. Probe the write handle directly instead: the pipe
    state from NtQueryInformationFile (the same source gnulib's
    select emulation uses for pipe writability) plus a null
    WriteFile, either of which reports a disconnected pipe.
    Non-pipe stdout (console, file) is never reported.
    """
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        import msvcrt
        from ctypes import wintypes

        handle = ctypes.c_void_p(msvcrt.get_osfhandle(fd))
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        kernel32.GetFileType.argtypes = [ctypes.c_void_p]
        kernel32.GetFileType.restype = wintypes.DWORD
        if kernel32.GetFileType(handle) != 3:  # FILE_TYPE_PIPE
            return False

        class _IoStatusBlock(ctypes.Structure):
            _fields_ = [
                ("status", ctypes.c_void_p),
                ("information", ctypes.c_size_t),
            ]

        class _FilePipeLocalInformation(ctypes.Structure):
            _fields_ = [
                ("named_pipe_type", wintypes.ULONG),
                ("named_pipe_configuration", wintypes.ULONG),
                ("maximum_instances", wintypes.ULONG),
                ("current_instances", wintypes.ULONG),
                ("inbound_quota", wintypes.ULONG),
                ("read_data_available", wintypes.ULONG),
                ("outbound_quota", wintypes.ULONG),
                ("write_quota_available", wintypes.ULONG),
                ("named_pipe_state", wintypes.ULONG),
                ("named_pipe_end", wintypes.ULONG),
            ]

        ntdll = ctypes.windll.ntdll  # type: ignore[attr-defined]
        iosb = _IoStatusBlock()
        info = _FilePipeLocalInformation()
        # FilePipeLocalInformation = 24; states: disconnected=1,
        # listening=2, connected=3, closing=4.
        status = ntdll.NtQueryInformationFile(
            handle,
            ctypes.byref(iosb),
            ctypes.byref(info),
            ctypes.sizeof(info),
            24,
        )
        if status >= 0 and info.named_pipe_state in (1, 4):
            return True

        written = wintypes.DWORD(0)
        kernel32.WriteFile.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.c_void_p,
        ]
        kernel32.WriteFile.restype = wintypes.BOOL
        if not kernel32.WriteFile(handle, None, 0, ctypes.byref(written), None):
            # ERROR_BROKEN_PIPE / ERROR_NO_DATA (pipe closing).
            return kernel32.GetLastError() in (109, 232)
        return False
    except Exception:
        return False


class CliEventEmitter:
    """Writes CLI stdout events and records a broken stdout pipe.

    The first BrokenPipeError marks output as failed, suppresses every
    later stdout write (so cleanup messages cannot interrupt cleanup),
    and notifies the registered callback so acquisition stops through the
    existing stop controller. The failure state is shared between the
    main thread and the measurement worker thread.
    """

    def __init__(self, print_fn=print, output_format: str = "text") -> None:  # noqa: ANN001
        self._print = print_fn
        self._output_format = output_format
        self._lock = threading.Lock()
        self._output_failed = False
        self._output_failure_message: str | None = None
        self._output_failure_callback = None
        self._monitor_stop: threading.Event | None = None
        self._monitor_thread: threading.Thread | None = None

    @property
    def output_format(self) -> str:
        return self._output_format

    @property
    def output_failed(self) -> bool:
        with self._lock:
            return self._output_failed

    @property
    def output_failure_message(self) -> str | None:
        with self._lock:
            return self._output_failure_message

    def set_output_failure_callback(self, callback) -> None:  # noqa: ANN001
        with self._lock:
            self._output_failure_callback = callback
            already_failed = self._output_failed
        if callback is None:
            self._stop_output_monitor()
        elif already_failed:
            callback()
        elif self._print is print:
            self._start_output_monitor()

    def _mark_output_failed(self, detail: str) -> None:
        with self._lock:
            if self._output_failed:
                return
            self._output_failed = True
            self._output_failure_message = f"stdout output failed: {detail}"
            callback = self._output_failure_callback
            self._redirect_stdout_to_devnull()
        if callback is not None:
            callback()

    def _start_output_monitor(self) -> None:
        # Acquisition can wait indefinitely for a trigger without
        # writing anything, so a stdout pipe that closes during the
        # wait would otherwise go undetected until the next write.
        # Poll the descriptor (and probe with a zero-byte write for
        # full-device errors) so the stop callback fires promptly.
        self._stop_output_monitor()
        stop = threading.Event()
        thread = threading.Thread(
            target=self._monitor_output,
            args=(stop,),
            name="meters-stdout-monitor",
            daemon=True,
        )
        self._monitor_stop = stop
        self._monitor_thread = thread
        thread.start()

    def _stop_output_monitor(self) -> None:
        stop, thread = self._monitor_stop, self._monitor_thread
        self._monitor_stop = None
        self._monitor_thread = None
        if stop is not None:
            stop.set()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)

    def _monitor_output(self, stop: threading.Event) -> None:
        try:
            fd = sys.stdout.fileno()
        except (OSError, ValueError):
            return
        poller = None
        if hasattr(select, "poll"):
            try:
                poller = select.poll()
                poller.register(fd, select.POLLOUT)
            except (OSError, ValueError):
                poller = None
        while not stop.wait(0.2):
            if self.output_failed:
                return
            if poller is not None:
                try:
                    events = poller.poll(0)
                except (OSError, ValueError):
                    poller = None
                    events = []
                if any(
                    mask & (select.POLLERR | select.POLLHUP | select.POLLNVAL)
                    for _fd, mask in events
                ):
                    self._mark_output_failed("[Errno 32] Broken pipe")
                    return
            if _windows_stdout_pipe_broken(fd):
                self._mark_output_failed("[Errno 32] Broken pipe")
                return
            try:
                os.write(fd, b"")
            except OSError as exc:
                if is_output_pipe_error(exc):
                    self._mark_output_failed(str(exc).strip() or "Broken pipe")
                return

    def _write_stdout(self, text: str) -> bool:
        with self._lock:
            if self._output_failed:
                return False
            try:
                self._print(text)
                if self._print is print:
                    sys.stdout.flush()
            except OSError as exc:
                if not is_output_pipe_error(exc):
                    raise
                detail = str(exc).strip() or "Broken pipe"
            else:
                return True
        self._mark_output_failed(detail)
        return False

    def _redirect_stdout_to_devnull(self) -> None:
        # Only for the real print path; injected print functions own
        # their sink.
        if self._print is not print:
            return
        redirect_stream_to_devnull(sys.stdout)

    def _write_stderr(self, text: str) -> None:
        if self._print is print:
            # stderr is the last diagnostic channel; if it is also
            # closed there is nowhere left to report, and the exit
            # code still carries the failure. The redirect inside
            # write_stderr_line keeps the buffered remainder from
            # turning the exit code into 120 at shutdown.
            write_stderr_line(text)
            return
        try:
            self._print(text, file=sys.stderr)
        except OSError as exc:
            if not is_output_pipe_error(exc):
                raise

    def _emit_json(self, payload: dict) -> None:
        self._write_stdout(json.dumps(payload, sort_keys=True))

    def status(self, message: str, **fields) -> None:  # noqa: ANN003
        if self._output_format == "jsonl":
            payload = {
                "event": "status",
                "message": message,
                "schema_version": WORKER_SCHEMA_VERSION,
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            }
            payload.update(fields)
            payload.setdefault("worker_state", "running")
            fatal = payload.get("fatal_error")
            payload["fatal_error"] = (
                common_error("execution", "acquisition_failed", fatal)
                if isinstance(fatal, str) and fatal else None
            )
            self._emit_json(payload)
            return
        self._write_stdout(f"[status] {message}")

    def sample(self, sample, captured: int, **fields) -> None:  # noqa: ANN001, ANN003
        if self._output_format == "jsonl":
            payload = {
                "captured": captured,
                "event": "sample",
                "measurement_type": sample.measurement_type,
                "measurement_metadata": sample.measurement_metadata,
                "message": f"value={sample.value:g} {sample.unit}",
                "resource_id": sample.resource_id,
                "schema_version": WORKER_SCHEMA_VERSION,
                "status": sample.status,
                "timestamp_utc": sample.timestamp_utc.isoformat(),
                "trigger_id": sample.trigger_id,
                "trigger_metadata": sample.trigger_metadata,
                "trigger_source": sample.trigger_source,
                "unit": sample.unit,
                "value": sample.value,
            }
            payload.update(fields)
            self._emit_json(payload)

    def summary(
        self,
        captured: int,
        errors: int,
        fatal_error: str | None = None,
        ok: bool | None = None,
        **fields,  # noqa: ANN003
    ) -> None:
        if self._output_format == "jsonl":
            payload = {
                "captured": captured,
                "errors": errors,
                "event": "summary",
                "ok": fatal_error is None if ok is None else ok,
                "schema_version": WORKER_SCHEMA_VERSION,
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            }
            payload["fatal_error"] = (
                common_error("execution", "acquisition_failed", fatal_error)
                if fatal_error else None
            )
            payload.update(fields)
            payload["exit_code"] = 0 if payload["ok"] else 3
            self._emit_json(payload)
            return
        self._write_stdout(f"captured={captured} errors={errors}")

    def ready(self, host: str, port: int, **fields) -> None:  # noqa: ANN003
        if self._output_format != "jsonl":
            return
        base_url = f"http://{host}:{port}"
        payload = {
            "event": "ready",
            "host": host,
            "port": port,
            "schema_version": WORKER_SCHEMA_VERSION,
            "service": "keysight-meter",
            "status_url": f"{base_url}/status",
            "stop_url": f"{base_url}/stop",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "command_url": f"{base_url}/command",
        }
        payload.update(fields)
        payload["features"] = (
            {"common.streaming": {"contract_version": 1, "lifecycles": ["run_bound"]}}
            if "stream" in payload else {}
        )
        self._emit_json(payload)

    def line(self, message: str, **fields) -> None:  # noqa: ANN003
        if self._output_format == "jsonl":
            payload = {
                "event": "message",
                "message": message,
                "schema_version": WORKER_SCHEMA_VERSION,
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            }
            payload.update(fields)
            self._emit_json(payload)
            return
        self._write_stdout(message)

    def error(self, message: str, rc: int = 3, **fields) -> None:  # noqa: ANN003
        if self._output_format == "jsonl":
            scope = fields.pop("scope", "worker" if "run_id" in fields else "request")
            fatal = fields.pop("fatal", rc == 3 and scope == "worker")
            category = fields.pop("category", "validation" if rc == 2 else "worker")
            code = fields.pop("code", "invalid_request" if rc == 2 else "worker_failed")
            payload = {
                "event": "error",
                "message": message,
                "schema_version": WORKER_SCHEMA_VERSION,
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "exit_code": rc,
                "scope": scope,
                "fatal": fatal,
                "error": common_error(category, code, message),
            }
            payload.update(fields)
            self._emit_json(payload)
            return
        self._write_stderr(message)


class CliStartRunEventSink:
    def __init__(self, emitter: CliEventEmitter) -> None:
        self._emitter = emitter

    @property
    def output_failed(self) -> bool:
        return self._emitter.output_failed

    @property
    def output_failure_message(self) -> str | None:
        return self._emitter.output_failure_message

    def _runtime_fields(self, event: StartRunEvent) -> dict[str, object]:
        return {"run_id": event.run_id} if event.run_id is not None else {}

    def emit(self, event: StartRunEvent) -> None:
        fields = self._runtime_fields(event)
        if event.event == "status":
            fields.update(event.fields)
            self._emitter.status(event.message or "", **fields)
            return
        if event.event == "sample":
            self._emitter.sample(event.sample, int(event.captured or 0), **fields)
            return
        if event.event == "summary":
            fields.update(event.fields)
            self._emitter.summary(
                int(event.captured or 0),
                int(event.errors or 0),
                event.fatal_error,
                **fields,
            )
            return
        if event.event == "ready":
            if event.host is not None and event.port is not None:
                ready_fields = dict(fields)
                ready_fields.update(event.fields)
                if event.command_url is not None:
                    ready_fields["command_url"] = event.command_url
                if event.stop_url is not None:
                    ready_fields["stop_url"] = event.stop_url
                if event.status_url is not None:
                    ready_fields["status_url"] = event.status_url
                self._emitter.ready(event.host, event.port, **ready_fields)
            return
        if event.event == "error":
            fields.update(event.fields)
            fields.setdefault("scope", "worker")
            fields.setdefault("fatal", False)
            self._emitter.error(event.message or "", rc=3, **fields)
            return
        self._emitter.line(event.message or "", **fields)


def _emit_start_plan(plan: StartPlan, emitter: CliEventEmitter) -> None:
    if emitter.output_format == "jsonl":
        emitter._emit_json(
            {
                "dry_run_performs_visa_io": False,
                "dry_run_starts_http_server": False,
                "dry_run_writes_csv": False,
                "event": "dry_run",
                "schema_version": CLI_EVENT_SCHEMA_VERSION,
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "trigger_mode": plan.trigger_mode,
                "measurement_type": plan.measurement_type,
                "measurement_cli_name": plan.measurement_name,
                "measurement_unit": plan.measurement_unit,
                "csv_enabled": plan.csv_enabled,
                "csv_path": plan.csv_path,
                "resource": plan.resource,
                "simulate": plan.simulate,
                "dry_run": plan.dry_run,
                "scpi_commands": plan.scpi_commands,
                "read_path": plan.read_path,
                "cleanup_steps": plan.cleanup_steps,
                "notes": plan.notes,
            }
        )
        return
    emitter.line("dry-run plan:")
    emitter.line("  performs VISA I/O: false")
    emitter.line("  writes CSV: false")
    emitter.line("  starts HTTP server: false")
    emitter.line(f"  resource: {plan.resource}")
    emitter.line(f"  measurement: {plan.measurement_name} ({plan.measurement_unit})")
    emitter.line(f"  trigger_mode: {plan.trigger_mode}")
    if plan.csv_enabled:
        emitter.line(f"  csv_path: {plan.csv_path}")
    else:
        emitter.line("  CSV output for real run: disabled")
    emitter.line(f"  simulate: {plan.simulate}")
    emitter.line("  scpi:")
    for command in plan.scpi_commands:
        emitter.line(f"    {command}")
    emitter.line(f"  read_path: {plan.read_path}")
    emitter.line(f"  cleanup: {', '.join(plan.cleanup_steps)}")
    for note in plan.notes:
        emitter.line(f"  note: {note}")
