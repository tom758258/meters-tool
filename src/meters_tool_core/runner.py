from __future__ import annotations

from dataclasses import dataclass, field, replace
import re
import sys
import threading
import time
from typing import Any, Callable

from ._request_config import acquisition_config_from_start_request
from .acquisition import TriggerAcquisitionEngine
from .instrument import InstrumentError
from .instrument_backend import create_instrument_backend
from .measurement import create_measurement_plugin, normalize_measurement_type
from .models import InstrumentConfig, InstrumentProfile, StartRequest
from .session import (
    NoOpStartRunControls,
    SoftwareTriggerControlPlane,
    StartControlPlane,
    StartControlPlaneHandle,
    StartRunControls,
    StartRunEvent,
    StartRunEventSink,
    StartRunResult,
    StopController,
    new_run_id,
)
from .start_resolution import resolve_start_profile
from .storage import CsvWriter
from .streaming import RunBoundStreamState
from .support_policy import SUPPORT_POLICY_MODE_PRODUCT, validate_start_workflow_support
from .trigger import SoftwareTriggerAdapter, TriggerRouter
from .validation import resolve_csv_path, resolve_trigger_mode, validate_start_request


@dataclass(frozen=True)
class StartRunnerDependencies:
    instrument_backend_factory: Callable[..., Any] = field(default_factory=lambda: create_instrument_backend)
    router_factory: Callable[..., Any] = field(default_factory=lambda: TriggerRouter)
    storage_factory: Callable[..., Any] = field(default_factory=lambda: CsvWriter)
    measurement_factory: Callable[..., Any] = field(default_factory=lambda: create_measurement_plugin)
    engine_factory: Callable[..., Any] = field(default_factory=lambda: TriggerAcquisitionEngine)
    server_factory: Callable[..., Any] = field(default_factory=lambda: SoftwareTriggerAdapter)
    thread_factory: Callable[..., threading.Thread] = field(default_factory=lambda: threading.Thread)
    sleep: Callable[[float], None] = field(default_factory=lambda: time.sleep)


def _run_start_session(
    request: StartRequest,
    trigger_mode: str,
    profile: InstrumentProfile,
    event_sink: StartRunEventSink,
    controls: StartRunControls | None,
    control_plane: StartControlPlane | None = None,
    run_id: str | None = None,
    dependencies: StartRunnerDependencies | None = None,
    *,
    support_policy_mode: str = SUPPORT_POLICY_MODE_PRODUCT,
    stream_state: RunBoundStreamState | None = None,
    cleanup_failures: list[str] | None = None,
) -> StartRunResult:
    active_run_id = run_id or (stream_state.run_id if stream_state is not None else new_run_id())
    if stream_state is not None:
        if stream_state.run_id != active_run_id:
            raise ValueError("stream state run_id must match the acquisition run")
        if stream_state.status_fields()["stream"]["state"] != "waiting":
            raise ValueError("stream state cannot be reused for another acquisition")
    request, profile = resolve_start_profile(request)
    # `trigger_mode` is retained for public API compatibility; the runner
    # recomputes the effective mode from the resolved request.
    effective_trigger_mode = resolve_trigger_mode(request)
    validate_start_request(
        request, effective_trigger_mode, instrument_profile=profile,
        streaming=stream_state is not None,
    )
    validate_start_workflow_support(
        request,
        effective_trigger_mode,
        profile,
        support_policy_mode=support_policy_mode,
    )

    deps = dependencies or StartRunnerDependencies()
    active_controls = controls or NoOpStartRunControls()
    active_control_plane = control_plane or SoftwareTriggerControlPlane(deps.server_factory)
    measurement_type = normalize_measurement_type(request.measurement)
    resolved_csv_path = resolve_csv_path(request.csv) if request.csv_enabled else None
    csv_path = str(resolved_csv_path) if resolved_csv_path is not None else None
    if request.csv_enabled and request.csv is None:
        event_sink.emit(StartRunEvent.message_event(active_run_id, f"csv output path: {csv_path}"))
    iconfig = InstrumentConfig(
        resource_string=request.resource,
        timeout_ms=request.timeout_ms,
        expected_model=profile.model,
        visa_library=request.visa_library,
    )
    aconfig = acquisition_config_from_start_request(request, measurement_type)
    instrument = deps.instrument_backend_factory(
        iconfig,
        simulate=request.simulate,
        measurement_type=measurement_type,
    )
    router = deps.router_factory(max_pending_events=request.sw_queue_max)
    storage = deps.storage_factory(resolved_csv_path) if resolved_csv_path is not None else None
    if callable(getattr(storage, "configure_output", None)):
        storage.configure_output(request.csv_format, request.csv_time_columns)
    measurement = deps.measurement_factory(measurement_type)

    def stream_fields() -> dict[str, object]:
        return stream_state.status_fields() if stream_state is not None else {}

    def emit_status(message: str) -> None:
        fatal = engine.fatal_error or runtime_fatal_error
        state = "failed" if fatal else "stopping" if stop_controller.stop else "running"
        event_sink.emit(StartRunEvent.status_event(
            active_run_id, message, **engine_result_fields(), **stream_fields(),
            worker_state=state, fatal_error=fatal,
        ))

    def activate_stream() -> None:
        if stream_state is not None and stream_state.activate():
            emit_status("stream active")

    engine = deps.engine_factory(
        instrument=instrument,
        measurement=measurement,
        storage=storage,
        config=aconfig,
        router=router,
        status_cb=emit_status,
        sample_cb=lambda sample, captured: event_sink.emit(
            StartRunEvent.sample_event(active_run_id, sample, captured)
        ),
        instrument_profile=profile,
        **({"active_cb": activate_stream} if stream_state is not None else {}),
    )

    stop_controller = StopController(engine.stop)
    runtime_fatal_error: str | None = None

    def output_failed() -> bool:
        return bool(getattr(event_sink, "output_failed", False))

    def note_output_failure() -> bool:
        nonlocal runtime_fatal_error
        if not output_failed():
            return False
        if runtime_fatal_error is None and not engine.fatal_error:
            message = getattr(event_sink, "output_failure_message", None)
            runtime_fatal_error = message or "stdout output failed"
        return True

    control_error_emitted = False

    def note_control_plane_failure() -> bool:
        nonlocal runtime_fatal_error
        if control_handle is None:
            return False
        failure = control_handle.failure
        if not failure:
            return False
        if runtime_fatal_error is None and not engine.fatal_error:
            runtime_fatal_error = f"software trigger server failed: {failure}"
        return True

    def emit_message(message: str) -> None:
        event_sink.emit(StartRunEvent.message_event(active_run_id, message))

    def emit_error(message: str, *, code: str = "acquisition_failed") -> None:
        event_sink.emit(StartRunEvent.error_event(
            active_run_id, message, category="execution", code=code, fatal=True,
        ))

    # Final cleanup is a chain of independent steps in a fixed order
    # (wait worker, release_to_local, close, cleanup_release_to_local,
    # stop HTTP, uninstall controls). A step that raises must not skip
    # the remaining steps: the failure is recorded as a cleanup
    # diagnostic (step name and exception type only, so a VISA error
    # cannot leak a resource string into the evidence) and overrides
    # an otherwise successful result, mirroring output or control
    # plane failure during final cleanup. BaseExceptions are recorded
    # the same way, the remaining steps still run, and the first one
    # is re-raised after cleanup unless another exception is already
    # propagating.
    if cleanup_failures is None:
        cleanup_failures = []
    cleanup_base_exceptions: list[BaseException] = []

    def emit_cleanup_message(message: str) -> None:
        try:
            emit_message(message)
        except Exception as exc:  # noqa: BLE001 - cleanup must finish
            cleanup_failures.append(
                f"cleanup message failed: {type(exc).__name__}"
            )
        except BaseException as exc:
            cleanup_failures.append(
                f"cleanup message interrupted: {type(exc).__name__}"
            )
            cleanup_base_exceptions.append(exc)

    def cleanup_step(step: str, action: Callable[[], Any]) -> Any:
        try:
            result = action()
            if result is False:
                failure = f"{step} failed: returned False"
                cleanup_failures.append(failure)
                emit_cleanup_message(f"cleanup failed: {failure}")
            return result
        except Exception as exc:  # noqa: BLE001 - cleanup must finish
            failure = f"{step} failed: {type(exc).__name__}"
            cleanup_failures.append(failure)
            emit_cleanup_message(f"cleanup failed: {failure}")
            return None
        except BaseException as exc:
            failure = f"{step} interrupted: {type(exc).__name__}"
            cleanup_failures.append(failure)
            cleanup_base_exceptions.append(exc)
            emit_cleanup_message(f"cleanup failed: {failure}")
            return None

    def record_cleanup_failures(failures: list[str]) -> None:
        for failure in failures:
            cleanup_failures.append(failure)
            emit_cleanup_message(f"cleanup failed: {failure}")

    def release_result_failures(step: str, result: Any) -> list[str]:
        """Failure signals in a release status string.

        Release steps report per-command outcomes as
        ``name:ok`` / ``name:failed:<ExceptionType>`` tokens instead
        of raising. A failed token is a cleanup failure exactly
        like a raised error: the instrument may still be remote or
        armed. Two signals are not failures: ``control_ren``
        outcomes (supplementary REN release; ``SYST:LOC`` is the
        release itself, and LAN paths are known to report
        control_ren failures while local state is reached) and
        success spellings such as ``simulated_*`` / ``dry_run_*`` /
        ``release:ok``. Only the token name and a type-shaped
        suffix are recorded, never arbitrary backend text.
        """
        if not isinstance(result, str):
            return []
        if result in ("not_connected", "pyvisa_unavailable"):
            return [f"{step} failed: {result}"]
        failures: list[str] = []
        for token in result.split(", "):
            match = re.fullmatch(
                r"([A-Za-z0-9_*():]+):failed(?::([A-Za-z0-9_.]+))?", token
            )
            if match is None:
                if ":failed" in token and not token.startswith("control_ren"):
                    name = token.split(":failed", 1)[0]
                    if re.fullmatch(r"[A-Za-z0-9_*():]+", name):
                        failures.append(f"{step} failed: {name}")
                continue
            name, exc_type = match.groups()
            if name.startswith("control_ren"):
                continue
            suffix = f":{exc_type}" if exc_type else ""
            failures.append(f"{step} failed: {name}:failed{suffix}")
        return failures

    def engine_result_fields() -> dict[str, object]:
        provider = getattr(engine, "result_fields", None)
        if not callable(provider):
            return {}
        fields = provider()
        return fields if isinstance(fields, dict) else {}

    def engine_ok() -> bool:
        if engine.fatal_error or runtime_fatal_error or output_failed():
            return False
        value = getattr(engine, "ok", None)
        if value is None:
            return True
        return bool(value)

    def emit_summary() -> None:
        note_output_failure()
        fields = engine_result_fields()
        fields["ok"] = engine_ok()
        event_sink.emit(
            StartRunEvent.summary_event(
                active_run_id,
                engine.stats.captured,
                engine.stats.errors,
                engine.fatal_error or runtime_fatal_error,
                **fields,
            )
        )

    def drain_stop_messages() -> None:
        for message in stop_controller.pop_messages():
            emit_message(message)

    def result(
        *,
        ok: bool,
        reason: str,
        control: StartControlPlaneHandle | None,
        fatal_error: str | None = None,
    ) -> StartRunResult:
        note_output_failure()
        return StartRunResult(
            run_id=active_run_id,
            ok=ok,
            reason=reason,
            captured=engine.stats.captured,
            errors=engine.stats.errors,
            fatal_error=(
                fatal_error
                if fatal_error is not None
                else engine.fatal_error or runtime_fatal_error
            ),
            csv_path=csv_path,
            control=control,
            **engine_result_fields(),
        )

    def worker_status() -> dict[str, object]:
        return {
            **engine_result_fields(),
            **stream_fields(),
            "run_id": active_run_id,
            "status": "stopping" if stop_controller.stop else "running",
            "captured": engine.stats.captured,
            "errors": engine.stats.errors,
            "fatal_error": engine.fatal_error or runtime_fatal_error,
        }

    def output_error_result(
        control: StartControlPlaneHandle | None,
    ) -> StartRunResult:
        note_output_failure()
        emit_error(f"error: {runtime_fatal_error}", code="output_failed")
        emit_summary()
        return result(ok=False, reason="output_error", control=control)

    worker: threading.Thread | None = None
    connected = False
    control_handle: StartControlPlaneHandle | None = None
    try:
        try:
            active_controls.install(stop_controller)
        except Exception as exc:
            # Installing stop controls is a startup stage: report it
            # like the other startup failures instead of a traceback,
            # and let the finally block uninstall whatever was
            # partially installed.
            runtime_fatal_error = (
                f"failed to install stop controls: {type(exc).__name__}"
            )
            emit_error(f"error: {runtime_fatal_error}", code="startup_failed")
            emit_summary()
            return result(
                ok=False, reason="startup_error", control=control_handle
            )
        if note_output_failure():
            # Output already failed before startup; do not connect or
            # start measurement.
            return output_error_result(control_handle)
        try:
            instrument.connect()
            connected = True
        except InstrumentError as exc:
            # Type only: a VISA connection error message can
            # contain the resource string.
            fatal = f"connection failed: {type(exc).__name__}"
            emit_error(f"error: {fatal}", code="connection_failed")
            return result(
                ok=False,
                reason="connect_error",
                control=control_handle,
                fatal_error=fatal,
            )
        try:
            active_controls.after_connect(event_sink, active_run_id)
        except Exception as exc:
            runtime_fatal_error = (
                f"failed to install stop controls: {type(exc).__name__}"
            )
            emit_error(f"error: {runtime_fatal_error}", code="startup_failed")
            emit_summary()
            return result(
                ok=False, reason="startup_error", control=control_handle
            )
        if note_output_failure():
            return output_error_result(control_handle)
        try:
            control_handle = active_control_plane.start(
                router=router,
                port=request.sw_trigger_port,
                min_interval_ms=request.sw_min_interval_ms,
                queue_max=request.sw_queue_max,
                stop_cb=stop_controller.request_http_stop,
                status_provider=worker_status,
                run_id=active_run_id,
            )
        except Exception as exc:
            # A fixed control port that cannot be bound (for example it is
            # already in use), or a serving thread that cannot start after
            # a successful bind, is a startup failure: report error +
            # failed summary with the same run_id, never emit
            # ready/active/ended, do not start measurement, and let the
            # finally block clean up the connected instrument. The
            # requested port is not changed.
            runtime_fatal_error = (
                "failed to start software trigger server on port "
                f"{request.sw_trigger_port}: {type(exc).__name__}"
            )
            emit_error(f"error: {runtime_fatal_error}", code="startup_failed")
            emit_summary()
            return result(
                ok=False, reason="startup_error", control=control_handle
            )
        if control_handle.active:
            emit_message(f"command endpoint: {control_handle.command_url}")
            emit_message(f"software stop endpoint: {control_handle.stop_url}")
            emit_message(f"software status endpoint: {control_handle.status_url}")
            emit_message("local stop keys: Ctrl+C, Ctrl+Break, q")
            event_sink.emit(StartRunEvent.ready_event(
                active_run_id, control_handle,
                **(stream_state.ready_fields() if stream_state is not None else {}),
            ))
        if note_output_failure():
            # Ready (or a startup message) could not be delivered; do not
            # start the measurement worker.
            return output_error_result(control_handle)
        if note_control_plane_failure():
            # The serving loop died after the startup grace window but
            # before measurement; do not start a run whose control
            # plane cannot accept command/stop/status requests.
            control_error_emitted = True
            emit_error(
                f"error: {runtime_fatal_error}", code="control_plane_failed"
            )
            emit_summary()
            return result(
                ok=False, reason="control_plane_error", control=control_handle
            )

        def run_worker() -> None:
            nonlocal runtime_fatal_error
            try:
                engine.run(
                    trigger_mode=effective_trigger_mode,
                    hardware_trigger_slope=request.hw_trigger_slope,
                )
            except Exception as exc:
                runtime_fatal_error = (
                    f"measurement worker failed: {type(exc).__name__}"
                )

        try:
            worker = deps.thread_factory(
                target=run_worker,
                kwargs={},
                daemon=True,
            )
            worker.start()
        except Exception as exc:
            # Same startup-failure contract as the control plane: a
            # worker thread that cannot start reports error + failed
            # summary instead of a traceback, and the finally block
            # stops the control plane and cleans up the instrument.
            worker = None
            runtime_fatal_error = (
                f"failed to start measurement worker: {type(exc).__name__}"
            )
            emit_error(f"error: {runtime_fatal_error}", code="startup_failed")
            emit_summary()
            return result(
                ok=False, reason="startup_error", control=control_handle
            )
        try:
            while worker.is_alive() and not stop_controller.stop:
                drain_stop_messages()
                if note_output_failure():
                    stop_controller.request_output_stop()
                    break
                if note_control_plane_failure():
                    # No command/stop/status request can arrive any
                    # more; a waiting acquisition must stop instead
                    # of waiting for a trigger that cannot be sent.
                    stop_controller.request_control_plane_stop()
                    break
                if active_controls.poll_stop_requested():
                    stop_controller.request_signal_stop()
                    drain_stop_messages()
                    break
                deps.sleep(0.2)
            drain_stop_messages()
            if note_output_failure():
                stop_controller.request_output_stop()
            note_control_plane_failure()
            if not worker.is_alive() and not stop_controller.stop:
                if engine.fatal_error or runtime_fatal_error:
                    code = (
                        "control_plane_failed"
                        if runtime_fatal_error is not None
                        and runtime_fatal_error.startswith(
                            "software trigger server failed:"
                        )
                        and not engine.fatal_error
                        else "acquisition_failed"
                    )
                    emit_error(
                        f"error: {engine.fatal_error or runtime_fatal_error}",
                        code=code,
                    )
                    control_error_emitted = True
                else:
                    emit_message("measurement worker exited before stop was requested")
        except KeyboardInterrupt:
            stop_controller.request_signal_stop()
            drain_stop_messages()
            while worker.is_alive():
                try:
                    worker.join(timeout=0.2)
                    if not worker.is_alive():
                        break
                except KeyboardInterrupt:
                    stop_controller.request_signal_stop()
                    drain_stop_messages()
                    break
        finally:
            emit_cleanup_message("main cleanup starting")
            cleanup_step("engine stop", engine.stop)

            def wait_for_worker() -> None:
                if worker.is_alive():
                    emit_cleanup_message(
                        "waiting for measurement worker to stop"
                    )
                    worker.join()

            cleanup_step("worker join", wait_for_worker)
        if cleanup_failures and not engine.fatal_error and runtime_fatal_error is None:
            # Main cleanup failed before the summary; the summary
            # itself carries the failure instead of reporting success.
            runtime_fatal_error = "cleanup failed: " + "; ".join(cleanup_failures)
            emit_error(f"error: {runtime_fatal_error}", code="cleanup_failed")
        if stream_state is not None and stream_state.end():
            emit_status("stream ended")
        if (
            note_control_plane_failure()
            and runtime_fatal_error is not None
            and runtime_fatal_error.startswith("software trigger server failed:")
            and not control_error_emitted
        ):
            control_error_emitted = True
            emit_error(
                f"error: {runtime_fatal_error}", code="control_plane_failed"
            )
        fatal_before_summary = engine.fatal_error or runtime_fatal_error
        emit_summary()
        if note_output_failure() and not fatal_before_summary:
            # Output failed during the run, the stream-ended status, or
            # the summary itself; the run is not a success even though
            # cleanup completed.
            return result(ok=False, reason="output_error", control=control_handle)
        if engine.fatal_error or runtime_fatal_error:
            return result(ok=False, reason="fatal_error", control=control_handle)
        if not engine_ok():
            reason = getattr(engine, "result_reason", "incomplete")
            return result(ok=False, reason=reason, control=control_handle)
        return result(ok=True, reason="completed", control=control_handle)
    finally:
        # Every step runs even when an earlier step fails; the order
        # is unchanged. Synchronous instrument calls cannot be given
        # a deadline without abandoning a session another thread may
        # still own, so a step that never returns still blocks here;
        # the HTTP stop is already bounded by the control plane.
        try:
            emit_cleanup_message("final cleanup starting")

            # Ensure worker exits before final release/close.
            def wait_for_worker() -> None:
                if worker is not None and worker.is_alive():
                    emit_cleanup_message("waiting worker to fully stop...")
                    worker.join()

            cleanup_step("worker join", wait_for_worker)

            # Release instrument control before closing the session.
            if connected:
                rel = cleanup_step(
                    "release_to_local", instrument.release_to_local
                )
                if rel is not None:
                    emit_cleanup_message(f"release_to_local: {rel}")
                    # Retry once on transient session instability.
                    # Only the final attempt's outcome is evidence:
                    # a retry that succeeds supersedes the transient
                    # failure that triggered it.
                    if isinstance(rel, str) and "SYST:LOC:failed" in rel:
                        cleanup_step(
                            "release_to_local retry delay",
                            lambda: deps.sleep(1.0),
                        )
                        rel2 = cleanup_step(
                            "release_to_local retry",
                            instrument.release_to_local,
                        )
                        if rel2 is not None:
                            emit_cleanup_message(
                                f"release_to_local retry: {rel2}"
                            )
                            record_cleanup_failures(
                                release_result_failures(
                                    "release_to_local retry", rel2
                                )
                            )
                    else:
                        record_cleanup_failures(
                            release_result_failures("release_to_local", rel)
                        )
                cleanup_step("instrument close", instrument.close)
                cleanup_rel = cleanup_step(
                    "cleanup_release_to_local",
                    instrument.cleanup_release_to_local,
                )
                if cleanup_rel is not None:
                    emit_cleanup_message(
                        f"cleanup_release_to_local: {cleanup_rel}"
                    )
                    record_cleanup_failures(
                        release_result_failures(
                            "cleanup_release_to_local", cleanup_rel
                        )
                    )
            emit_cleanup_message("stopping software trigger server")
            if control_handle is not None:
                try:
                    control_handle.stop()
                except Exception as exc:  # noqa: BLE001 - cleanup must finish
                    failure_message = type(exc).__name__
                    cleanup_step(
                        "software trigger server failure record",
                        lambda: control_handle.record_failure(failure_message),
                    )
                except BaseException as exc:
                    failure_message = type(exc).__name__
                    cleanup_step(
                        "software trigger server failure record",
                        lambda: control_handle.record_failure(failure_message),
                    )
                    cleanup_failures.append(
                        f"software trigger server stop interrupted: "
                        f"{type(exc).__name__}"
                    )
                    cleanup_base_exceptions.append(exc)
            failure_check_failed = False

            def check_control_failure() -> str | None:
                nonlocal failure_check_failed
                try:
                    return control_handle.failure
                except BaseException:
                    failure_check_failed = True
                    raise

            failure = (
                cleanup_step(
                    "software trigger server failure check",
                    check_control_failure,
                )
                if control_handle is not None
                else None
            )
            if failure:
                # The summary may already have been emitted as ok;
                # this cleanup diagnostic plus the non-success result
                # and exit code are the evidence, mirroring output
                # failure during final cleanup. The already-sent
                # summary is not rewritten.
                emit_cleanup_message(
                    f"software trigger server failed: {failure}"
                )
            elif not failure_check_failed:
                emit_cleanup_message("software trigger server stopped")
        finally:
            cleanup_step("controls uninstall", active_controls.uninstall)
        if cleanup_base_exceptions and sys.exc_info()[0] is None:
            raise cleanup_base_exceptions[0]


def run_start_session(
    request: StartRequest,
    trigger_mode: str,
    profile: InstrumentProfile,
    event_sink: StartRunEventSink,
    controls: StartRunControls | None,
    control_plane: StartControlPlane | None = None,
    run_id: str | None = None,
    dependencies: StartRunnerDependencies | None = None,
    *,
    support_policy_mode: str = SUPPORT_POLICY_MODE_PRODUCT,
    stream_state: RunBoundStreamState | None = None,
) -> StartRunResult:
    cleanup_failures: list[str] = []
    result = _run_start_session(
        request,
        trigger_mode,
        profile,
        event_sink,
        controls,
        control_plane=control_plane,
        run_id=run_id,
        dependencies=dependencies,
        support_policy_mode=support_policy_mode,
        stream_state=stream_state,
        cleanup_failures=cleanup_failures,
    )
    output_failed = bool(getattr(event_sink, "output_failed", False))
    try:
        control_failure = (
            result.control.failure if result.control is not None else None
        )
    except Exception as exc:  # noqa: BLE001 - evidence check must not traceback
        control_failure = None
        cleanup_failures.append(
            f"software trigger server failure check failed: "
            f"{type(exc).__name__}"
        )
    cleanup_failure = (
        "cleanup failed: " + "; ".join(cleanup_failures)
        if cleanup_failures
        else None
    )
    if result.ok and (output_failed or control_failure or cleanup_failure):
        # Output, the control plane, or a cleanup step failed after
        # the summary was emitted, during final cleanup. Cleanup has
        # completed; the run still must not be reported as a success,
        # and the already-sent summary is not rewritten.
        if output_failed:
            message = getattr(event_sink, "output_failure_message", None)
            return replace(
                result,
                ok=False,
                reason="output_error",
                fatal_error=message or "stdout output failed",
            )
        if control_failure:
            return replace(
                result,
                ok=False,
                reason="control_plane_error",
                fatal_error=f"software trigger server failed: {control_failure}",
            )
        return replace(
            result,
            ok=False,
            reason="cleanup_error",
            fatal_error=cleanup_failure,
        )
    if result.fatal_error is None and (control_failure or cleanup_failure):
        # The run already failed for another reason; keep that
        # evidence and only fill in a missing fatal error.
        return replace(
            result,
            fatal_error=(
                f"software trigger server failed: {control_failure}"
                if control_failure
                else cleanup_failure
            ),
        )
    return result
