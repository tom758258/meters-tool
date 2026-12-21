from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace
import threading
import time
import unittest
from unittest.mock import patch

from meters_tool_core.acquisition import TriggerAcquisitionEngine
from meters_tool_core.instrument import InstrumentError
from meters_tool_core.models import (
    KEYSIGHT_34460A_PROFILE,
    KEYSIGHT_34461A_PROFILE,
    StartRequest,
    get_default_instrument_profile,
)
from meters_tool_core.runner import (
    StartRunnerDependencies,
    StopController,
    run_start_session,
)
from meters_tool_core.session import NoOpControlPlane, StartRunEvent
from meters_tool_core.support_policy import SUPPORT_POLICY_MODE_VALIDATION
from meters_tool_core.simulator import SimulatedVisaInstrument
from meters_tool_core.streaming import RunBoundStreamState


def make_start_request(**overrides) -> StartRequest:  # noqa: ANN003
    values = {
        "resource": "SIM::34461A",
        "csv": "data\\runner.csv",
        "simulate": True,
        "trigger_mode": "immediate",
        "max_samples": 1,
    }
    values.update(overrides)
    return StartRequest(**values)


class RecordingEventSink:
    def __init__(self) -> None:
        self.events: list[StartRunEvent] = []

    def emit(self, event: StartRunEvent) -> None:
        self.events.append(event)

    def by_type(self, event_type: str) -> list[StartRunEvent]:
        return [event for event in self.events if event.event == event_type]


class OutputFailingEventSink(RecordingEventSink):
    """Records events and reports output failure from a chosen event on."""

    def __init__(self, fail_on_event: str | None = None, fail_on_message: str | None = None):
        super().__init__()
        self.output_failed = fail_on_event is None and fail_on_message is None
        self.output_failure_message = "stdout output failed: Broken pipe"
        self._fail_on_event = fail_on_event
        self._fail_on_message = fail_on_message

    def emit(self, event: StartRunEvent) -> None:
        super().emit(event)
        if event.event == self._fail_on_event:
            self.output_failed = True
        if self._fail_on_message is not None and event.message == self._fail_on_message:
            self.output_failed = True


class RecordingControls:
    def __init__(self, operations: list[str]) -> None:
        self._operations = operations

    def install(self, stop_controller: StopController) -> None:
        self._operations.append("controls_install")
        self._stop_controller = stop_controller

    def after_connect(self, _event_sink: RecordingEventSink, _run_id: str) -> None:
        self._operations.append("controls_after_connect")

    def poll_stop_requested(self) -> bool:
        return False

    def uninstall(self) -> None:
        self._operations.append("controls_uninstall")


class RecordingInstrument:
    resource_id = "SIM::34461A"

    def __init__(self, operations: list[str], *, connect_error: bool = False) -> None:
        self._operations = operations
        self._connect_error = connect_error

    def connect(self) -> None:
        self._operations.append("connect")
        if self._connect_error:
            raise InstrumentError("unsupported instrument identity")

    def release_to_local(self) -> str:
        self._operations.append("release_to_local")
        return "release:ok"

    def close(self) -> None:
        self._operations.append("close")

    def cleanup_release_to_local(self) -> str:
        self._operations.append("cleanup_release_to_local")
        return "cleanup:ok"


class RecordingStorage:
    def __init__(self, _path) -> None:  # noqa: ANN001
        return


class RecordingEngine:
    def __init__(
        self,
        *,
        operations: list[str],
        captured: int = 1,
        errors: int = 0,
        fatal_error: str | None = None,
    ) -> None:
        self._operations = operations
        self.stats = SimpleNamespace(captured=0, errors=0)
        self.fatal_error = None
        self._captured = captured
        self._errors = errors
        self._run_fatal_error = fatal_error

    def run(self, *, trigger_mode: str, hardware_trigger_slope: str) -> None:
        self._operations.append(f"engine_run:{trigger_mode}:{hardware_trigger_slope}")
        self.stats.captured = self._captured
        self.stats.errors = self._errors
        self.fatal_error = self._run_fatal_error

    def stop(self) -> None:
        self._operations.append("engine_stop")


class SlowStoppingEngine(RecordingEngine):
    def __init__(self, *, operations: list[str]) -> None:
        super().__init__(operations=operations)
        self._stopped = threading.Event()

    def run(self, *, trigger_mode: str, hardware_trigger_slope: str) -> None:  # noqa: ARG002
        self._stopped.wait()
        self._operations.append("tail_start")
        time.sleep(2.1)
        self._operations.append("tail_done")

    def stop(self) -> None:
        self._stopped.set()


class RaisingEngine(RecordingEngine):
    ok = True

    def run(self, *, trigger_mode: str, hardware_trigger_slope: str) -> None:  # noqa: ARG002
        raise RuntimeError("configure failed")


class CompletedThread:
    def __init__(self, *, target, kwargs, daemon):  # noqa: ANN001, ARG002
        self._target = target
        self._kwargs = kwargs
        self._alive = False

    def start(self) -> None:
        self._alive = True
        self._target(**self._kwargs)
        self._alive = False

    def is_alive(self) -> bool:
        return self._alive

    def join(self, timeout=None) -> None:  # noqa: ANN001, ARG002
        self._alive = False


class RecordingServer:
    def __init__(self, operations: list[str], *_args, status_provider=None, **_kwargs) -> None:  # noqa: ANN001
        self._operations = operations
        self._status_provider = status_provider

    def start(self) -> tuple[str, int]:
        self._operations.append("server_start")
        assert self._status_provider is not None
        status = self._status_provider()
        self._operations.append(f"status:{status['status']}")
        return "127.0.0.1", 8765

    def stop(self) -> None:
        self._operations.append("server_stop")


class StopControllerTests(unittest.TestCase):
    def test_signal_stop_first_interrupt_is_graceful(self):
        calls = []
        controller = StopController(lambda: calls.append("stop"))

        controller.request_signal_stop()

        self.assertTrue(controller.stop)
        self.assertFalse(controller.force)
        self.assertEqual(1, controller.interrupt_count)
        self.assertEqual(["stop"], calls)
        self.assertEqual(1, len(controller.pop_messages()))

    def test_signal_stop_second_interrupt_preserves_stop_request(self):
        calls = []
        controller = StopController(lambda: calls.append("stop"))

        controller.request_signal_stop()
        controller.request_signal_stop()

        self.assertTrue(controller.stop)
        self.assertTrue(controller.force)
        self.assertEqual(2, controller.interrupt_count)
        self.assertEqual(["stop", "stop"], calls)
        self.assertEqual(2, len(controller.pop_messages()))

    def test_output_stop_stops_engine_without_interrupt_message(self):
        calls = []
        controller = StopController(lambda: calls.append("stop"))
        controller.request_output_stop()
        self.assertTrue(controller.stop)
        self.assertEqual(["stop"], calls)
        self.assertEqual([], controller.pop_messages())

    def test_http_stop_does_not_count_as_keyboard_interrupt(self):
        calls = []
        controller = StopController(lambda: calls.append("stop"))

        controller.request_http_stop()

        self.assertTrue(controller.stop)
        self.assertFalse(controller.force)
        self.assertEqual(0, controller.interrupt_count)
        self.assertEqual(["stop"], calls)
        self.assertEqual([], controller.pop_messages())


class CoreRunnerTests(unittest.TestCase):
    def test_stop_before_worker_preserves_reason_and_skips_instrument_setup(self):
        for mode in ("immediate-custom", "software-custom", "external-custom"):
            with self.subTest(mode=mode):
                gate = threading.Event()
                entered = threading.Event()
                operations = []
                controls = RecordingControls(operations)
                engines = []

                class GatedThread(threading.Thread):
                    def run(self):
                        entered.set()
                        if not gate.wait(1):
                            return
                        super().run()

                    def start(self):
                        super().start()
                        self_test.assertTrue(entered.wait(1))
                        controls._stop_controller.request_signal_stop()
                        gate.set()

                def engine_factory(**kwargs):
                    engine = TriggerAcquisitionEngine(**kwargs)
                    engines.append(engine)
                    return engine

                simulator_write = SimulatedVisaInstrument.write

                def write_command(instrument, command):
                    simulator_write(instrument, command)
                    if command == "INIT":
                        # Bound the regression path if a stopped worker starts acquisition.
                        engines[0].stop("probe_bound")

                self_test = self
                with (
                    patch.object(
                        SimulatedVisaInstrument, "write", autospec=True,
                        side_effect=write_command,
                    ) as write,
                    patch.object(SimulatedVisaInstrument, "release_to_local", return_value="ok") as release,
                    patch.object(SimulatedVisaInstrument, "close") as close,
                ):
                    result = run_start_session(
                        make_start_request(
                            trigger_mode=mode, max_samples=None, csv_enabled=False,
                            trigger_count_infinite=True, sample_count=1,
                            allow_buffer_overflow_risk=True,
                        ),
                        mode, KEYSIGHT_34461A_PROFILE, RecordingEventSink(), controls,
                        control_plane=NoOpControlPlane(),
                        dependencies=StartRunnerDependencies(
                            engine_factory=engine_factory, thread_factory=GatedThread,
                        ),
                    )

                self.assertEqual("stop_requested", result.stop_reason)
                self.assertEqual(0, result.captured)
                self.assertTrue(result.ok)
                write.assert_not_called()
                release.assert_called_once()
                close.assert_called_once()

    def test_stop_waits_for_worker_tail_before_release(self):
        operations: list[str] = []
        sink = RecordingEventSink()

        class StopControls(RecordingControls):
            def poll_stop_requested(self) -> bool:
                return True

        deps = replace(
            self._dependencies(operations),
            engine_factory=lambda **_kwargs: SlowStoppingEngine(operations=operations),
            thread_factory=threading.Thread,
        )
        result = run_start_session(
            make_start_request(trigger_timeout_ms=500), "immediate", get_default_instrument_profile(),
            sink, StopControls(operations), control_plane=NoOpControlPlane(),
            dependencies=deps,
        )

        self.assertTrue(result.ok)
        self.assertLess(operations.index("tail_done"), operations.index("release_to_local"))

    def test_runner_exception_makes_summary_unsuccessful_even_when_engine_ok_is_true(self):
        operations: list[str] = []
        sink = RecordingEventSink()
        deps = replace(
            self._dependencies(operations),
            engine_factory=lambda **_kwargs: RaisingEngine(operations=operations),
        )

        result = run_start_session(
            make_start_request(), "immediate", get_default_instrument_profile(),
            sink, RecordingControls(operations), dependencies=deps,
        )

        self.assertFalse(result.ok)
        summary = sink.by_type("summary")[0]
        self.assertFalse(summary.fields["ok"])
        self.assertEqual(
            "measurement worker failed: RuntimeError", summary.fatal_error
        )

    def _dependencies(
        self,
        operations: list[str],
        *,
        connect_error: bool = False,
        fatal_error: str | None = None,
        errors: int = 0,
        expected_visa_library: str | None = None,
    ) -> StartRunnerDependencies:
        def instrument_factory(config, *, simulate, measurement_type):  # noqa: ANN001
            self.assertEqual("SIM::34461A", config.resource_string)
            self.assertEqual(expected_visa_library, config.visa_library)
            self.assertTrue(simulate)
            self.assertEqual("current_dc", measurement_type)
            return RecordingInstrument(operations, connect_error=connect_error)

        def engine_factory(**_kwargs):  # noqa: ANN003
            return RecordingEngine(
                operations=operations,
                errors=errors,
                fatal_error=fatal_error,
            )

        def server_factory(*args, **kwargs):  # noqa: ANN002, ANN003
            return RecordingServer(operations, *args, **kwargs)

        return StartRunnerDependencies(
            instrument_backend_factory=instrument_factory,
            storage_factory=RecordingStorage,
            measurement_factory=lambda _measurement_type: object(),
            engine_factory=engine_factory,
            server_factory=server_factory,
            thread_factory=CompletedThread,
            sleep=lambda _seconds: None,
        )

    def _live_dependencies(
        self,
        operations: list[str],
        *,
        expected_model: str,
        expected_resource: str = "USB0::FAKE::INSTR",
        expected_visa_library: str | None = None,
        expected_measurement_type: str = "voltage_dc",
    ) -> StartRunnerDependencies:
        def instrument_factory(config, *, simulate, measurement_type):  # noqa: ANN001
            self.assertEqual(expected_resource, config.resource_string)
            self.assertEqual(expected_model, config.expected_model)
            self.assertEqual(expected_visa_library, config.visa_library)
            self.assertFalse(simulate)
            self.assertEqual(expected_measurement_type, measurement_type)
            operations.append(f"factory:{config.expected_model}")
            return RecordingInstrument(operations)

        def engine_factory(**_kwargs):  # noqa: ANN003
            return RecordingEngine(operations=operations)

        def server_factory(*args, **kwargs):  # noqa: ANN002, ANN003
            return RecordingServer(operations, *args, **kwargs)

        return StartRunnerDependencies(
            instrument_backend_factory=instrument_factory,
            storage_factory=RecordingStorage,
            measurement_factory=lambda _measurement_type: object(),
            engine_factory=engine_factory,
            server_factory=server_factory,
            thread_factory=CompletedThread,
            sleep=lambda _seconds: None,
        )

    def test_run_start_session_delegates_runtime_components_and_cleans_up_success(self):
        operations: list[str] = []
        sink = RecordingEventSink()

        result = run_start_session(
            make_start_request(),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            run_id="run-123",
            dependencies=self._dependencies(operations),
        )

        self.assertTrue(result.ok)
        self.assertEqual("completed", result.reason)
        self.assertEqual("run-123", result.run_id)
        summaries = sink.by_type("summary")
        self.assertEqual(1, len(summaries))
        self.assertEqual(
            (1, 0, None),
            (summaries[0].captured, summaries[0].errors, summaries[0].fatal_error),
        )
        ready_events = sink.by_type("ready")
        self.assertEqual(1, len(ready_events))
        self.assertEqual(("127.0.0.1", 8765), (ready_events[0].host, ready_events[0].port))
        self.assertIn("engine_run:immediate:neg", operations)
        cleanup_order = [
            "release_to_local",
            "close",
            "cleanup_release_to_local",
            "server_stop",
            "controls_uninstall",
        ]
        positions = [operations.index(step) for step in cleanup_order]
        self.assertEqual(sorted(positions), positions)

    def test_run_start_session_threads_visa_library_to_instrument_config(self):
        operations: list[str] = []
        sink = RecordingEventSink()

        result = run_start_session(
            make_start_request(visa_library="@py"),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            run_id="run-123",
            dependencies=self._dependencies(operations, expected_visa_library="@py"),
        )

        self.assertTrue(result.ok)

    def test_run_start_session_connect_error_skips_instrument_cleanup(self):
        operations: list[str] = []
        sink = RecordingEventSink()

        result = run_start_session(
            make_start_request(),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            run_id="run-123",
            dependencies=self._dependencies(operations, connect_error=True),
        )

        self.assertFalse(result.ok)
        self.assertEqual("connect_error", result.reason)
        self.assertEqual(
            ["error: connection failed: InstrumentError"],
            [event.message for event in sink.by_type("error")],
        )
        self.assertNotIn("release_to_local", operations)
        self.assertNotIn("close", operations)
        self.assertNotIn("cleanup_release_to_local", operations)
        self.assertNotIn("server_stop", operations)

    def test_control_port_in_use_reports_startup_failure_and_cleans_up(self):
        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                operations: list[str] = []
                sink = RecordingEventSink()
                deps = self._dependencies(operations)

                class OccupiedServer:
                    def start(self):
                        raise OSError(98, "Address already in use")

                    def stop(self):  # pragma: no cover - never started
                        operations.append("server_stop")

                deps = replace(deps, server_factory=lambda *a, **k: OccupiedServer())
                stream_state = RunBoundStreamState("run-123") if streaming else None
                result = run_start_session(
                    make_start_request(sw_trigger_port=8765, csv_enabled=False),
                    "immediate",
                    get_default_instrument_profile(),
                    sink,
                    RecordingControls(operations),
                    run_id="run-123",
                    dependencies=deps,
                    **({"stream_state": stream_state} if stream_state else {}),
                )

                self.assertFalse(result.ok)
                self.assertEqual("startup_error", result.reason)
                self.assertIn("8765", result.fatal_error)
                self.assertEqual([], sink.by_type("ready"))
                self.assertEqual([], sink.by_type("sample"))
                statuses = [event.message for event in sink.by_type("status")]
                self.assertNotIn("stream active", statuses)
                self.assertNotIn("stream ended", statuses)
                errors = sink.by_type("error")
                summaries = sink.by_type("summary")
                self.assertEqual(1, len(errors))
                self.assertEqual(1, len(summaries))
                self.assertEqual("run-123", errors[0].run_id)
                self.assertEqual(errors[0].run_id, summaries[0].run_id)
                self.assertEqual("startup_failed", errors[0].fields["code"])
                self.assertFalse(summaries[0].fields["ok"])
                self.assertIn("OSError", summaries[0].fatal_error)
                self.assertNotIn("Address already in use", summaries[0].fatal_error)
                self.assertNotIn("engine_run:immediate:neg", operations)
                cleanup_order = [
                    "release_to_local",
                    "close",
                    "cleanup_release_to_local",
                    "controls_uninstall",
                ]
                positions = [operations.index(step) for step in cleanup_order]
                self.assertEqual(sorted(positions), positions)
                self.assertNotIn("server_stop", operations)

    def test_control_thread_start_failure_reports_startup_failure(self):
        # Bind succeeds but the serving thread cannot start: same
        # structured startup failure as an occupied port, with cleanup.
        operations: list[str] = []
        sink = RecordingEventSink()
        deps = self._dependencies(operations)

        class ThreadStartFailingServer:
            def start(self):
                raise RuntimeError("can't start new thread")

            def stop(self):  # pragma: no cover - never started
                operations.append("server_stop")

        deps = replace(
            deps, server_factory=lambda *a, **k: ThreadStartFailingServer()
        )
        result = run_start_session(
            make_start_request(sw_trigger_port=8765, csv_enabled=False),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            run_id="run-123",
            dependencies=deps,
        )
        self.assertFalse(result.ok)
        self.assertEqual("startup_error", result.reason)
        self.assertEqual([], sink.by_type("ready"))
        errors = sink.by_type("error")
        summaries = sink.by_type("summary")
        self.assertEqual(1, len(errors))
        self.assertEqual(1, len(summaries))
        self.assertEqual(errors[0].run_id, summaries[0].run_id)
        self.assertEqual("startup_failed", errors[0].fields["code"])
        self.assertFalse(summaries[0].fields["ok"])
        cleanup_order = [
            "release_to_local",
            "close",
            "cleanup_release_to_local",
            "controls_uninstall",
        ]
        positions = [operations.index(step) for step in cleanup_order]
        self.assertEqual(sorted(positions), positions)

    def test_worker_thread_start_failure_reports_startup_failure(self):
        operations: list[str] = []
        sink = RecordingEventSink()
        deps = self._dependencies(operations)

        def failing_thread_factory(*args, **kwargs):
            raise RuntimeError("can't start new thread")

        deps = replace(deps, thread_factory=failing_thread_factory)
        result = run_start_session(
            make_start_request(csv_enabled=False),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            run_id="run-123",
            dependencies=deps,
        )
        self.assertFalse(result.ok)
        self.assertEqual("startup_error", result.reason)
        errors = sink.by_type("error")
        summaries = sink.by_type("summary")
        self.assertEqual(1, len(errors))
        self.assertEqual(1, len(summaries))
        self.assertEqual(errors[0].run_id, summaries[0].run_id)
        self.assertEqual("startup_failed", errors[0].fields["code"])
        self.assertFalse(summaries[0].fields["ok"])
        self.assertIn("release_to_local", operations)
        self.assertIn("server_stop", operations)

    def test_output_failure_before_startup_skips_connect_and_measurement(self):
        operations: list[str] = []
        sink = OutputFailingEventSink()
        result = run_start_session(
            make_start_request(csv_enabled=False),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            run_id="run-123",
            dependencies=self._dependencies(operations),
        )
        self.assertFalse(result.ok)
        self.assertEqual("output_error", result.reason)
        self.assertNotIn("connect", operations)
        self.assertNotIn("engine_run:immediate:neg", operations)
        self.assertEqual(1, len(sink.by_type("error")))
        self.assertFalse(sink.by_type("summary")[0].fields["ok"])
        self.assertIn("controls_uninstall", operations)

    def test_output_failure_on_ready_skips_measurement_but_cleans_up(self):
        operations: list[str] = []
        sink = OutputFailingEventSink(fail_on_event="ready")
        result = run_start_session(
            make_start_request(csv_enabled=False),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            run_id="run-123",
            dependencies=self._dependencies(operations),
        )
        self.assertFalse(result.ok)
        self.assertEqual("output_error", result.reason)
        self.assertNotIn("engine_run:immediate:neg", operations)
        cleanup_order = [
            "release_to_local",
            "close",
            "cleanup_release_to_local",
            "server_stop",
            "controls_uninstall",
        ]
        positions = [operations.index(step) for step in cleanup_order]
        self.assertEqual(sorted(positions), positions)

    def test_output_failure_during_final_cleanup_overrides_success(self):
        operations: list[str] = []
        sink = OutputFailingEventSink(fail_on_message="final cleanup starting")
        result = run_start_session(
            make_start_request(csv_enabled=False),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            run_id="run-123",
            dependencies=self._dependencies(operations),
        )
        # The summary was already emitted as ok before output failed;
        # the result must still not be a success, and cleanup completes
        # in the original order.
        self.assertTrue(sink.by_type("summary")[0].fields["ok"])
        self.assertFalse(result.ok)
        self.assertEqual("output_error", result.reason)
        cleanup_order = [
            "release_to_local",
            "close",
            "cleanup_release_to_local",
            "server_stop",
            "controls_uninstall",
        ]
        positions = [operations.index(step) for step in cleanup_order]
        self.assertEqual(sorted(positions), positions)

    def test_control_plane_death_during_run_fails_summary(self):
        operations: list[str] = []
        sink = RecordingEventSink()
        deps = self._dependencies(operations)
        servers = []

        class DyingServer(RecordingServer):
            failure_message = None

            def stop(self) -> None:
                operations.append("server_stop")

        def server_factory(*args, **kwargs):  # noqa: ANN002, ANN003
            server = DyingServer(operations, *args, **kwargs)
            servers.append(server)
            return server

        def engine_factory(**_kwargs):  # noqa: ANN003
            class DyingEngine(RecordingEngine):
                def run(self, *, trigger_mode, hardware_trigger_slope):  # noqa: ANN001
                    servers[0].failure_message = "injected serve death"
                    super().run(
                        trigger_mode=trigger_mode,
                        hardware_trigger_slope=hardware_trigger_slope,
                    )

            return DyingEngine(operations=operations)

        deps = replace(deps, server_factory=server_factory, engine_factory=engine_factory)
        result = run_start_session(
            make_start_request(csv_enabled=False),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            run_id="run-123",
            dependencies=deps,
        )
        self.assertFalse(result.ok)
        self.assertIn("injected serve death", result.fatal_error)
        errors = sink.by_type("error")
        summaries = sink.by_type("summary")
        self.assertEqual(1, len(errors))
        self.assertEqual("control_plane_failed", errors[0].fields["code"])
        self.assertFalse(summaries[0].fields["ok"])
        self.assertIn("injected serve death", summaries[0].fatal_error)
        cleanup_order = [
            "release_to_local",
            "close",
            "cleanup_release_to_local",
            "server_stop",
            "controls_uninstall",
        ]
        positions = [operations.index(step) for step in cleanup_order]
        self.assertEqual(sorted(positions), positions)

    def test_control_plane_death_while_waiting_stops_worker(self):
        operations: list[str] = []
        sink = RecordingEventSink()
        deps = self._dependencies(operations)
        servers = []

        class DyingServer(RecordingServer):
            failure_message = None

        def server_factory(*args, **kwargs):  # noqa: ANN002, ANN003
            server = DyingServer(operations, *args, **kwargs)
            servers.append(server)
            return server

        def engine_factory(**_kwargs):  # noqa: ANN003
            class WaitingEngine(RecordingEngine):
                def __init__(self) -> None:
                    super().__init__(operations=operations)
                    self._stopped = threading.Event()

                def run(self, *, trigger_mode, hardware_trigger_slope):  # noqa: ANN001, ARG002
                    # No trigger can arrive once the control plane is
                    # dead; only the runner's failure detection (via
                    # engine.stop) may end this wait.
                    self._stopped.wait(timeout=10)
                    operations.append("waiting_engine_exited")

                def stop(self) -> None:
                    operations.append("engine_stop")
                    self._stopped.set()

            return WaitingEngine()

        def die() -> None:
            servers[0].failure_message = "injected serve death"

        timer = threading.Timer(0.1, die)
        deps = replace(
            deps,
            server_factory=server_factory,
            engine_factory=engine_factory,
            thread_factory=threading.Thread,
            sleep=time.sleep,
        )
        timer.start()
        try:
            result = run_start_session(
                make_start_request(csv_enabled=False, trigger_mode="software"),
                "software",
                get_default_instrument_profile(),
                sink,
                RecordingControls(operations),
                run_id="run-123",
                dependencies=deps,
            )
        finally:
            timer.cancel()
        self.assertFalse(result.ok)
        self.assertIn("waiting_engine_exited", operations)
        self.assertFalse(sink.by_type("summary")[0].fields["ok"])
        self.assertIn("server_stop", operations)
        self.assertIn("controls_uninstall", operations)

    def test_control_plane_death_after_summary_overrides_success(self):
        for mode in ("death_on_stop", "stop_raises"):
            with self.subTest(mode=mode):
                operations: list[str] = []
                sink = RecordingEventSink()
                deps = self._dependencies(operations)

                class LateDyingServer(RecordingServer):
                    failure_message = None

                    def stop(self) -> None:
                        operations.append("server_stop")
                        if mode == "death_on_stop":
                            self.failure_message = "injected serve death"
                        else:
                            raise RuntimeError("injected stop failure")

                deps = replace(
                    deps,
                    server_factory=lambda *a, **k: LateDyingServer(
                        operations, *a, **k
                    ),
                )
                result = run_start_session(
                    make_start_request(csv_enabled=False),
                    "immediate",
                    get_default_instrument_profile(),
                    sink,
                    RecordingControls(operations),
                    run_id="run-123",
                    dependencies=deps,
                )
                # Summary was already emitted as ok and is not
                # rewritten; the result, cleanup diagnostic, and exit
                # code carry the failure instead.
                self.assertTrue(sink.by_type("summary")[0].fields["ok"])
                self.assertFalse(result.ok)
                self.assertEqual("control_plane_error", result.reason)
                if mode == "death_on_stop":
                    self.assertIn("injected", result.fatal_error)
                else:
                    # Stop diagnostics record the exception type
                    # only, never its message.
                    self.assertIn("RuntimeError", result.fatal_error)
                    self.assertNotIn("injected stop failure", result.fatal_error)
                messages = [event.message for event in sink.by_type("message")]
                self.assertTrue(
                    any("software trigger server failed:" in m for m in messages)
                )
                cleanup_order = [
                    "release_to_local",
                    "close",
                    "cleanup_release_to_local",
                    "server_stop",
                    "controls_uninstall",
                ]
                positions = [operations.index(step) for step in cleanup_order]
                self.assertEqual(sorted(positions), positions)

    def _cleanup_failing_dependencies(self, operations, failing, **kwargs):  # noqa: ANN001, ANN003
        deps = self._dependencies(operations, **kwargs)

        class FailingInstrument(RecordingInstrument):
            def release_to_local(self) -> str:
                operations.append("release_to_local")
                if "release_to_local" in failing:
                    raise RuntimeError("injected release failure SECRET")
                return "release:ok"

            def close(self) -> None:
                operations.append("close")
                if "close" in failing:
                    raise failing["close"]

            def cleanup_release_to_local(self) -> str:
                operations.append("cleanup_release_to_local")
                if "cleanup_release_to_local" in failing:
                    raise RuntimeError("injected cleanup release failure")
                return "cleanup:ok"

        class FailingEngine(RecordingEngine):
            def stop(self) -> None:
                operations.append("engine_stop")
                if "engine_stop" in failing:
                    raise RuntimeError("injected engine stop failure")

        return replace(
            deps,
            instrument_backend_factory=lambda *_a, **_k: FailingInstrument(operations),
            engine_factory=lambda **_k: FailingEngine(
                operations=operations,
                errors=kwargs.get("errors", 0),
                fatal_error=kwargs.get("fatal_error"),
            ),
        )

    def _assert_cleanup_order(self, operations, *, server_stop=True):  # noqa: ANN001
        cleanup_order = [
            "release_to_local",
            "close",
            "cleanup_release_to_local",
            *(["server_stop"] if server_stop else []),
            "controls_uninstall",
        ]
        positions = [operations.index(step) for step in cleanup_order]
        self.assertEqual(sorted(positions), positions)

    def test_final_cleanup_step_failure_never_skips_remaining_steps(self):
        # Each final-cleanup step raising in turn: the remaining
        # steps still run in order, a cleanup diagnostic is emitted,
        # and the already-sent ok summary is not rewritten while the
        # result becomes a failure.
        for step in (
            "release_to_local",
            "close",
            "cleanup_release_to_local",
            "controls_uninstall",
        ):
            with self.subTest(step=step):
                operations: list[str] = []
                sink = RecordingEventSink()
                failing = {step: RuntimeError("injected close failure SECRET")}
                deps = self._cleanup_failing_dependencies(operations, failing)

                class FailingControls(RecordingControls):
                    def uninstall(self) -> None:
                        operations.append("controls_uninstall")
                        if step == "controls_uninstall":
                            raise RuntimeError("injected uninstall failure")

                result = run_start_session(
                    make_start_request(csv_enabled=False),
                    "immediate",
                    get_default_instrument_profile(),
                    sink,
                    FailingControls(operations),
                    run_id="run-123",
                    dependencies=deps,
                )

                self.assertTrue(sink.by_type("summary")[0].fields["ok"])
                self.assertFalse(result.ok)
                self.assertEqual("cleanup_error", result.reason)
                self.assertIn("cleanup failed:", result.fatal_error)
                self.assertNotIn("SECRET", result.fatal_error)
                messages = [event.message for event in sink.by_type("message")]
                self.assertTrue(
                    any(m.startswith("cleanup failed:") for m in messages)
                )
                self.assertFalse(any("SECRET" in m for m in messages))
                self._assert_cleanup_order(operations)

    def test_final_cleanup_multiple_failures_all_recorded(self):
        operations: list[str] = []
        sink = RecordingEventSink()
        failing = {
            "release_to_local": True,
            "close": RuntimeError("injected close failure"),
            "cleanup_release_to_local": True,
        }
        deps = self._cleanup_failing_dependencies(operations, failing)

        class FailingControls(RecordingControls):
            def uninstall(self) -> None:
                operations.append("controls_uninstall")
                raise RuntimeError("injected uninstall failure")

        result = run_start_session(
            make_start_request(csv_enabled=False),
            "immediate",
            get_default_instrument_profile(),
            sink,
            FailingControls(operations),
            run_id="run-123",
            dependencies=deps,
        )

        self.assertFalse(result.ok)
        for step in (
            "release_to_local",
            "instrument close",
            "cleanup_release_to_local",
            "controls uninstall",
        ):
            self.assertIn(step, result.fatal_error)
        self._assert_cleanup_order(operations)

    def _return_value_cleanup_dependencies(
        self, operations, release_results, cleanup_result, **kwargs
    ):  # noqa: ANN001, ANN003
        deps = self._dependencies(operations, **kwargs)
        results = list(release_results)

        class ReturnValueInstrument(RecordingInstrument):
            def release_to_local(self) -> str:
                operations.append("release_to_local")
                return results.pop(0) if results else "release:ok"

            def cleanup_release_to_local(self) -> str:
                operations.append("cleanup_release_to_local")
                return cleanup_result

        return replace(
            deps,
            instrument_backend_factory=lambda *_a, **_k: ReturnValueInstrument(
                operations
            ),
            sleep=lambda _seconds: None,
        )

    def test_return_value_cleanup_failures_override_success(self):
        # Release steps report failure by status string instead of
        # raising; that evidence must override success exactly
        # like a raised cleanup error, with every step still run.
        failed_release = (
            "visa_clear:ok, *CLS:ok, ABOR:ok, "
            "SYST:LOC:failed:VisaIOError, control_ren(0):ok"
        )
        cases = {
            "release_and_cleanup_failed": (
                [failed_release, failed_release],
                "cleanup_open_or_release:failed:VisaIOError",
                ("release_to_local retry failed: SYST:LOC:failed:VisaIOError",
                 "cleanup_release_to_local failed: "
                 "cleanup_open_or_release:failed:VisaIOError"),
            ),
            "abort_token_failed": (
                ["visa_clear:ok, ABOR:failed:VisaIOError, SYST:LOC:ok"],
                "cleanup:ok",
                ("release_to_local failed: ABOR:failed:VisaIOError",),
            ),
            "clear_token_failed": (
                ["visa_clear:failed:VisaIOError, SYST:LOC:ok"],
                "cleanup:ok",
                ("release_to_local failed: visa_clear:failed:VisaIOError",),
            ),
            "cleanup_close_failed": (
                ["release:ok"],
                "cleanup_open:ok, SYST:LOC:ok, "
                "cleanup_close:failed:VisaIOError, cleanup_rm_close:ok",
                ("cleanup_release_to_local failed: "
                 "cleanup_close:failed:VisaIOError",),
            ),
            "not_connected": (
                ["not_connected"],
                "cleanup:ok",
                ("release_to_local failed: not_connected",),
            ),
            "pyvisa_unavailable": (
                ["release:ok"],
                "pyvisa_unavailable",
                ("cleanup_release_to_local failed: pyvisa_unavailable",),
            ),
        }
        for name, (release_results, cleanup_result, expected) in cases.items():
            with self.subTest(case=name):
                operations: list[str] = []
                sink = RecordingEventSink()
                deps = self._return_value_cleanup_dependencies(
                    operations, release_results, cleanup_result
                )
                result = run_start_session(
                    make_start_request(csv_enabled=False),
                    "immediate",
                    get_default_instrument_profile(),
                    sink,
                    RecordingControls(operations),
                    run_id="run-123",
                    dependencies=deps,
                )
                self.assertTrue(sink.by_type("summary")[0].fields["ok"])
                self.assertFalse(result.ok)
                self.assertEqual("cleanup_error", result.reason)
                for fragment in expected:
                    self.assertIn(fragment, result.fatal_error)
                messages = [e.message for e in sink.by_type("message")]
                self.assertTrue(
                    any(m.startswith("cleanup failed:") for m in messages)
                )
                self._assert_cleanup_order(operations)

    def test_return_value_cleanup_success_spellings_do_not_fail(self):
        # A retry that succeeds supersedes the transient failure;
        # control_ren failures with SYST:LOC ok are the known LAN
        # spelling and must not be misread as cleanup failure.
        lan_release = (
            "visa_clear:ok, *CLS:ok, ABOR:ok, SYST:LOC:ok, "
            "control_ren(6):failed:VisaIOError, "
            "control_ren(0):failed:VisaIOError"
        )
        cases = {
            "retry_succeeds": (
                ["SYST:LOC:failed:VisaIOError", "SYST:LOC:ok"],
                "cleanup:ok",
            ),
            "lan_control_ren": (
                [lan_release],
                f"cleanup_open:ok, {lan_release}, "
                "cleanup_close:ok, cleanup_rm_close:ok",
            ),
            "simulated": (
                ["simulated_release_to_local"],
                "simulated_cleanup_release_to_local",
            ),
            "dry_run": (
                ["dry_run_release_to_local"],
                "dry_run_cleanup_release_to_local",
            ),
        }
        for name, (release_results, cleanup_result) in cases.items():
            with self.subTest(case=name):
                operations: list[str] = []
                sink = RecordingEventSink()
                deps = self._return_value_cleanup_dependencies(
                    operations, release_results, cleanup_result
                )
                result = run_start_session(
                    make_start_request(csv_enabled=False),
                    "immediate",
                    get_default_instrument_profile(),
                    sink,
                    RecordingControls(operations),
                    run_id="run-123",
                    dependencies=deps,
                )
                self.assertTrue(result.ok, result.fatal_error)
                self.assertEqual("completed", result.reason)

    def test_return_value_cleanup_failure_keeps_existing_fatal(self):
        operations: list[str] = []
        sink = RecordingEventSink()
        deps = self._return_value_cleanup_dependencies(
            operations,
            ["SYST:LOC:failed:VisaIOError", "SYST:LOC:failed:VisaIOError"],
            "cleanup:ok",
            fatal_error="capture failure: VisaIOError",
        )
        result = run_start_session(
            make_start_request(csv_enabled=False),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            run_id="run-123",
            dependencies=deps,
        )
        self.assertFalse(result.ok)
        self.assertEqual("capture failure: VisaIOError", result.fatal_error)
        messages = [e.message for e in sink.by_type("message")]
        self.assertTrue(
            any("cleanup failed: release_to_local retry" in m for m in messages)
        )
        self._assert_cleanup_order(operations)

    def test_final_cleanup_base_exception_propagates_after_cleanup(self):
        for exc in (KeyboardInterrupt(), SystemExit(9)):
            with self.subTest(exc=type(exc).__name__):
                operations: list[str] = []
                sink = RecordingEventSink()
                deps = self._cleanup_failing_dependencies(
                    operations, {"close": exc}
                )
                with self.assertRaises(type(exc)):
                    run_start_session(
                        make_start_request(csv_enabled=False),
                        "immediate",
                        get_default_instrument_profile(),
                        sink,
                        RecordingControls(operations),
                        run_id="run-123",
                        dependencies=deps,
                    )
                self._assert_cleanup_order(operations)

    def test_cleanup_failure_preserves_existing_fatal_error(self):
        operations: list[str] = []
        sink = RecordingEventSink()
        deps = self._cleanup_failing_dependencies(
            operations,
            {"close": RuntimeError("injected close failure")},
            fatal_error="simulated read failure",
            errors=1,
        )
        result = run_start_session(
            make_start_request(csv_enabled=False),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            run_id="run-123",
            dependencies=deps,
        )
        self.assertFalse(result.ok)
        self.assertEqual("fatal_error", result.reason)
        self.assertEqual("simulated read failure", result.fatal_error)
        messages = [event.message for event in sink.by_type("message")]
        self.assertTrue(any(m.startswith("cleanup failed:") for m in messages))
        self._assert_cleanup_order(operations)

    def test_main_cleanup_failure_fails_summary(self):
        operations: list[str] = []
        sink = RecordingEventSink()
        deps = self._cleanup_failing_dependencies(
            operations, {"engine_stop": True}
        )
        result = run_start_session(
            make_start_request(csv_enabled=False),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            run_id="run-123",
            dependencies=deps,
        )
        self.assertFalse(result.ok)
        summary = sink.by_type("summary")[0]
        self.assertFalse(summary.fields["ok"])
        self.assertIn("engine stop failed", summary.fatal_error)
        errors = sink.by_type("error")
        self.assertEqual("cleanup_failed", errors[-1].fields["code"])
        self._assert_cleanup_order(operations)

    def test_worker_join_failure_still_cleans_up(self):
        operations: list[str] = []
        sink = RecordingEventSink()
        deps = self._dependencies(operations)

        class JoinFailingThread(CompletedThread):
            def start(self) -> None:
                self._alive = True
                self._target(**self._kwargs)

            def join(self, timeout=None) -> None:  # noqa: ANN001, ARG002
                operations.append("worker_join")
                raise RuntimeError("injected join failure")

        class StopControls(RecordingControls):
            def poll_stop_requested(self) -> bool:
                return True

        deps = replace(deps, thread_factory=JoinFailingThread)
        result = run_start_session(
            make_start_request(csv_enabled=False),
            "immediate",
            get_default_instrument_profile(),
            sink,
            StopControls(operations),
            run_id="run-123",
            dependencies=deps,
        )
        self.assertFalse(result.ok)
        self.assertIn("worker join failed", result.fatal_error)
        self.assertIn("worker_join", operations)
        self._assert_cleanup_order(operations)

    def test_cleanup_message_failure_still_cleans_up(self):
        operations: list[str] = []

        class CleanupMessageFailingSink(RecordingEventSink):
            def emit(self, event: StartRunEvent) -> None:
                if event.event == "message" and event.message.startswith(
                    ("final cleanup", "release_to_local:", "cleanup_",
                     "stopping software", "software trigger server stopped")
                ):
                    raise RuntimeError("injected message failure")
                super().emit(event)

        sink = CleanupMessageFailingSink()
        result = run_start_session(
            make_start_request(csv_enabled=False),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            run_id="run-123",
            dependencies=self._dependencies(operations),
        )
        self.assertFalse(result.ok)
        self.assertEqual("cleanup_error", result.reason)
        self.assertIn("cleanup message failed", result.fatal_error)
        self._assert_cleanup_order(operations)

    def test_startup_failure_cleanup_steps_are_independent(self):
        operations: list[str] = []
        sink = RecordingEventSink()
        deps = self._cleanup_failing_dependencies(
            operations, {"close": RuntimeError("injected close failure")}
        )

        class OccupiedServer(RecordingServer):
            def start(self):  # noqa: ANN202
                operations.append("server_start")
                raise OSError("address already in use")

        deps = replace(
            deps,
            server_factory=lambda *a, **k: OccupiedServer(operations, *a, **k),
        )
        result = run_start_session(
            make_start_request(csv_enabled=False),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            run_id="run-123",
            dependencies=deps,
        )
        self.assertFalse(result.ok)
        self.assertEqual("startup_error", result.reason)
        self.assertIn("failed to start software trigger server", result.fatal_error)
        self.assertFalse(sink.by_type("summary")[0].fields["ok"])
        self.assertNotIn("server_stop", operations)
        self._assert_cleanup_order(operations, server_stop=False)

    def test_controls_install_failure_is_startup_error_with_uninstall(self):
        for stage in ("install", "after_connect"):
            with self.subTest(stage=stage):
                operations: list[str] = []
                sink = RecordingEventSink()

                class FailingControls(RecordingControls):
                    def install(self, stop_controller) -> None:  # noqa: ANN001
                        operations.append("controls_install")
                        if stage == "install":
                            raise RuntimeError("injected install failure")

                    def after_connect(self, _sink, _run_id) -> None:  # noqa: ANN001
                        operations.append("controls_after_connect")
                        if stage == "after_connect":
                            raise RuntimeError("injected install failure")

                result = run_start_session(
                    make_start_request(csv_enabled=False),
                    "immediate",
                    get_default_instrument_profile(),
                    sink,
                    FailingControls(operations),
                    run_id="run-123",
                    dependencies=self._dependencies(operations),
                )
                self.assertFalse(result.ok)
                self.assertEqual("startup_error", result.reason)
                self.assertFalse(sink.by_type("summary")[0].fields["ok"])
                self.assertIn("controls_uninstall", operations)
                if stage == "install":
                    self.assertNotIn("connect", operations)
                else:
                    self._assert_cleanup_order(operations, server_stop=False)

    def test_run_start_session_fatal_error_returns_error_summary(self):
        operations: list[str] = []
        sink = RecordingEventSink()

        result = run_start_session(
            make_start_request(),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            run_id="run-123",
            dependencies=self._dependencies(operations, fatal_error="simulated read failure", errors=1),
        )

        self.assertFalse(result.ok)
        self.assertEqual("fatal_error", result.reason)
        self.assertEqual(
            ["error: simulated read failure"],
            [event.message for event in sink.by_type("error")],
        )
        summaries = sink.by_type("summary")
        self.assertEqual(1, len(summaries))
        self.assertEqual(
            (1, 1, "simulated read failure"),
            (summaries[0].captured, summaries[0].errors, summaries[0].fatal_error),
        )

    def test_run_start_session_can_disable_control_plane(self):
        operations: list[str] = []
        sink = RecordingEventSink()

        result = run_start_session(
            make_start_request(),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            control_plane=NoOpControlPlane(),
            run_id="run-123",
            dependencies=self._dependencies(operations),
        )

        self.assertTrue(result.ok)
        self.assertEqual([], sink.by_type("ready"))
        self.assertNotIn("server_start", operations)
        self.assertNotIn("server_stop", operations)

    def test_run_start_session_recomputes_immediate_trigger_mode_from_request(self):
        operations: list[str] = []
        sink = RecordingEventSink()

        result = run_start_session(
            make_start_request(trigger_mode="immediate"),
            "external",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            control_plane=NoOpControlPlane(),
            run_id="run-123",
            dependencies=self._dependencies(operations),
        )

        self.assertTrue(result.ok)
        self.assertIn("engine_run:immediate:neg", operations)
        self.assertNotIn("engine_run:external:neg", operations)

    def test_run_start_session_recomputes_external_trigger_mode_from_request(self):
        operations: list[str] = []
        sink = RecordingEventSink()

        result = run_start_session(
            make_start_request(trigger_mode="external"),
            "immediate",
            get_default_instrument_profile(),
            sink,
            RecordingControls(operations),
            control_plane=NoOpControlPlane(),
            run_id="run-123",
            dependencies=self._dependencies(operations),
        )

        self.assertTrue(result.ok)
        self.assertIn("engine_run:external:neg", operations)
        self.assertNotIn("engine_run:immediate:neg", operations)

    def test_live_runner_recomputed_trigger_mode_prevents_34460a_external_bypass(self):
        operations: list[str] = []
        sink = RecordingEventSink()
        request = StartRequest(
            resource="USB0::FAKE::INSTR",
            trigger_mode="external",
            measurement="voltage-dc",
            max_samples=1,
        )

        def fail_factory(*_args, **_kwargs):  # noqa: ANN002, ANN003
            operations.append("factory")
            raise AssertionError("backend factory must not be called")

        deps = StartRunnerDependencies(instrument_backend_factory=fail_factory)
        with (
            patch(
                "meters_tool_core.start_resolution.VisaInstrument.preflight_idn",
                return_value="Keysight Technologies,34460A,MY123,1.0",
            ),
            self.assertRaisesRegex(
                ValueError,
                "--trigger-mode external is not supported by 34460A",
            ),
        ):
            run_start_session(
                request,
                "immediate",
                KEYSIGHT_34461A_PROFILE,
                sink,
                RecordingControls(operations),
                dependencies=deps,
            )

        self.assertEqual([], operations)

    def test_live_runner_uses_idn_detected_profile_not_external_profile_argument(self):
        operations: list[str] = []
        sink = RecordingEventSink()
        request = StartRequest(
            resource="USB0::FAKE::INSTR",
            trigger_mode="immediate",
            measurement="voltage-dc",
            max_samples=1,
        )

        with patch(
            "meters_tool_core.start_resolution.VisaInstrument.preflight_idn",
            return_value="Keysight Technologies,34460A,MY123,1.0",
        ) as preflight:
            result = run_start_session(
                request,
                "immediate",
                KEYSIGHT_34461A_PROFILE,
                sink,
                RecordingControls(operations),
                control_plane=NoOpControlPlane(),
                run_id="run-live",
                dependencies=self._live_dependencies(
                    operations,
                    expected_model="34460A",
                ),
            )

        self.assertTrue(result.ok)
        self.assertIn("factory:34460A", operations)
        preflight.assert_called_once()

    def test_live_runner_omitted_model_uses_detected_34461a_profile(self):
        operations: list[str] = []
        sink = RecordingEventSink()
        request = StartRequest(
            resource="USB0::FAKE::INSTR",
            trigger_mode="immediate",
            measurement="voltage-dc",
            max_samples=1,
        )

        with patch(
            "meters_tool_core.start_resolution.VisaInstrument.preflight_idn",
            return_value="Keysight Technologies,34461A,MY123,1.0",
        ):
            result = run_start_session(
                request,
                "immediate",
                KEYSIGHT_34460A_PROFILE,
                sink,
                RecordingControls(operations),
                control_plane=NoOpControlPlane(),
                run_id="run-live",
                dependencies=self._live_dependencies(
                    operations,
                    expected_model="34461A",
                ),
            )

        self.assertTrue(result.ok)
        self.assertIn("factory:34461A", operations)

    def test_live_runner_allows_validated_34461a_lan_scopes_before_backend_factory(self):
        cases = [
            (
                StartRequest(
                    resource="TCPIP0::host::inst0::INSTR",
                    trigger_mode="immediate",
                    measurement="voltage-dc",
                    max_samples=1,
                ),
                None,
            ),
            (
                StartRequest(
                    resource="TCPIP::host::INSTR",
                    visa_library="@py",
                    trigger_mode="immediate",
                    measurement="voltage-dc",
                    max_samples=1,
                ),
                "@py",
            ),
        ]

        for request, expected_visa_library in cases:
            with self.subTest(visa_library=expected_visa_library):
                operations: list[str] = []
                sink = RecordingEventSink()

                with patch(
                    "meters_tool_core.start_resolution.VisaInstrument.preflight_idn",
                    return_value="Keysight Technologies,34461A,MY123,1.0",
                ):
                    result = run_start_session(
                        request,
                        "immediate",
                        KEYSIGHT_34461A_PROFILE,
                        sink,
                        RecordingControls(operations),
                        control_plane=NoOpControlPlane(),
                        run_id="run-live",
                        dependencies=self._live_dependencies(
                            operations,
                            expected_model="34461A",
                            expected_resource=request.resource,
                            expected_visa_library=expected_visa_library,
                        ),
                    )

                self.assertTrue(result.ok)
                self.assertIn("factory:34461A", operations)

    def test_live_runner_expected_model_mismatch_fails_before_backend_factory(self):
        operations: list[str] = []
        sink = RecordingEventSink()
        request = StartRequest(
            resource="USB0::FAKE::INSTR",
            instrument_model="34461A",
            trigger_mode="immediate",
            measurement="voltage-dc",
            max_samples=1,
        )

        def fail_factory(*_args, **_kwargs):  # noqa: ANN002, ANN003
            operations.append("factory")
            raise AssertionError("backend factory must not be called")

        deps = StartRunnerDependencies(instrument_backend_factory=fail_factory)
        with (
            patch(
                "meters_tool_core.start_resolution.VisaInstrument.preflight_idn",
                return_value="Keysight Technologies,34460A,MY123,1.0",
            ),
            self.assertRaisesRegex(
                ValueError,
                "Selected model 34461A does not match the connected instrument IDN 34460A",
            ),
        ):
            run_start_session(
                request,
                "immediate",
                KEYSIGHT_34461A_PROFILE,
                sink,
                RecordingControls(operations),
                dependencies=deps,
            )

        self.assertEqual([], operations)

    def test_live_runner_rejects_detected_34460a_unsupported_workflows_before_backend_factory(self):
        cases = [
            (
                StartRequest(
                    resource="USB0::FAKE::INSTR",
                    trigger_mode="external",
                    measurement="voltage-dc",
                    max_samples=1,
                ),
                "--trigger-mode external is not supported by 34460A",
            ),
            (
                StartRequest(
                    resource="USB0::FAKE::INSTR",
                    trigger_mode="external-custom",
                    measurement="voltage-dc",
                    trigger_count=1,
                    sample_count=1,
                ),
                "--trigger-mode external-custom is not supported by 34460A",
            ),
            (
                StartRequest(
                    resource="USB0::FAKE::INSTR",
                    trigger_mode="immediate",
                    measurement="current-dc",
                    max_samples=1,
                    auto_range=False,
                    measurement_range=10.0,
                ),
                "--range 10 is not valid",
            ),
            (
                StartRequest(
                    resource="USB0::FAKE::INSTR",
                    trigger_mode="immediate",
                    measurement="current-dc",
                    max_samples=1,
                    current_terminal=10,
                ),
                "--current-terminal can only be used",
            ),
            (
                StartRequest(
                    resource="USB0::FAKE::INSTR",
                    trigger_mode="immediate-custom",
                    measurement="voltage-dc",
                    trigger_count=1,
                    sample_count=1,
                    buffer_drain_size=1001,
                ),
                "--buffer-drain-size 1001 is outside the 34460A reading-memory range 1-1000",
            ),
            (
                StartRequest(
                    resource="TCPIP0::host::inst0::INSTR",
                    trigger_mode="immediate",
                    measurement="voltage-dc",
                    max_samples=1,
                ),
                "start-trigger-record is pending for transport=tcpip, backend=system_visa",
            ),
            (
                StartRequest(
                    resource="USB0::FAKE::INSTR",
                    visa_library="@py",
                    trigger_mode="immediate",
                    measurement="voltage-dc",
                    max_samples=1,
                ),
                "not registered for transport=usb, backend=pyvisa_py",
            ),
            (
                StartRequest(
                    resource="TCPIP::host::INSTR",
                    visa_library="@py",
                    trigger_mode="immediate",
                    measurement="voltage-dc",
                    max_samples=1,
                ),
                "start-trigger-record is pending for transport=tcpip, backend=pyvisa_py",
            ),
        ]

        for request, expected in cases:
            with self.subTest(expected=expected):
                operations: list[str] = []
                sink = RecordingEventSink()

                def fail_factory(*_args, **_kwargs):  # noqa: ANN002, ANN003
                    operations.append("factory")
                    raise AssertionError("backend factory must not be called")

                deps = StartRunnerDependencies(instrument_backend_factory=fail_factory)
                with (
                    patch(
                        "meters_tool_core.start_resolution.VisaInstrument.preflight_idn",
                        return_value="Keysight Technologies,34460A,MY123,1.0",
                    ),
                    self.assertRaises(ValueError) as exc,
                ):
                    run_start_session(
                        request,
                        request.trigger_mode or "software",
                        KEYSIGHT_34461A_PROFILE,
                        sink,
                        RecordingControls(operations),
                        dependencies=deps,
                    )

                self.assertIn(expected, str(exc.exception))
                self.assertEqual([], operations)

    def test_live_runner_validation_mode_allows_pending_34460a_lan_before_backend_factory(self):
        operations: list[str] = []
        sink = RecordingEventSink()
        request = StartRequest(
            resource="TCPIP0::host::inst0::INSTR",
            trigger_mode="immediate",
            measurement="voltage-dc",
            max_samples=1,
        )

        with patch(
            "meters_tool_core.start_resolution.VisaInstrument.preflight_idn",
            return_value="Keysight Technologies,34460A,MY123,1.0",
        ):
            result = run_start_session(
                request,
                "immediate",
                KEYSIGHT_34461A_PROFILE,
                sink,
                RecordingControls(operations),
                control_plane=NoOpControlPlane(),
                run_id="run-live",
                dependencies=self._live_dependencies(
                    operations,
                    expected_model="34460A",
                    expected_resource="TCPIP0::host::inst0::INSTR",
                ),
                support_policy_mode=SUPPORT_POLICY_MODE_VALIDATION,
            )

        self.assertTrue(result.ok)
        self.assertIn("factory:34460A", operations)

    def test_live_runner_product_mode_allows_promoted_34460a_ratio(self):
        operations: list[str] = []
        sink = RecordingEventSink()
        request = StartRequest(
            resource="USB0::FAKE::INSTR",
            trigger_mode="immediate",
            measurement="voltage-dc-ratio",
            max_samples=1,
        )

        with patch(
            "meters_tool_core.start_resolution.VisaInstrument.preflight_idn",
            return_value="Keysight Technologies,34460A,MY123,1.0",
        ):
            result = run_start_session(
                request,
                "external",
                KEYSIGHT_34461A_PROFILE,
                sink,
                RecordingControls(operations),
                run_id="run-live-ratio",
                dependencies=self._live_dependencies(
                    operations,
                    expected_model="34460A",
                    expected_measurement_type="voltage_dc_ratio",
                ),
            )

        self.assertTrue(result.ok)
        self.assertIn("factory:34460A", operations)
        self.assertIn("engine_run:immediate:neg", operations)
        self.assertNotIn("engine_run:external:neg", operations)
        cleanup_order = [
            "release_to_local",
            "close",
            "cleanup_release_to_local",
            "server_stop",
        ]
        positions = [operations.index(step) for step in cleanup_order]
        self.assertEqual(sorted(positions), positions)

    def test_live_runner_missing_feature_metadata_rejects_before_backend_factory(self):
        operations: list[str] = []
        request = StartRequest(
            resource="USB0::FAKE::INSTR",
            trigger_mode="immediate",
            measurement="voltage-dc",
            max_samples=1,
        )

        def fail_factory(*_args, **_kwargs):  # noqa: ANN002, ANN003
            operations.append("factory")
            raise AssertionError("backend factory must not be called")

        with (
            patch(
                "meters_tool_core.start_resolution.VisaInstrument.preflight_idn",
                return_value="Keysight Technologies,34460A,MY123,1.0",
            ),
            patch("meters_tool_core.support_policy.find_feature_support", return_value=None),
            self.assertRaisesRegex(
                ValueError,
                "live feature support is not registered for measurement=voltage-dc",
            ),
        ):
            run_start_session(
                request,
                "immediate",
                KEYSIGHT_34461A_PROFILE,
                RecordingEventSink(),
                RecordingControls(operations),
                dependencies=StartRunnerDependencies(
                    instrument_backend_factory=fail_factory
                ),
            )

        self.assertEqual([], operations)

    def test_dry_run_and_simulate_runner_resolution_do_not_query_live_idn(self):
        dry_run_request = StartRequest(
            resource="USB0::FAKE::INSTR",
            dry_run=True,
            trigger_mode="immediate",
            measurement="voltage-dc",
            max_samples=1,
        )
        with patch("meters_tool_core.start_resolution.VisaInstrument.preflight_idn") as preflight:
            with self.assertRaisesRegex(
                ValueError,
                "dry-run cannot auto-detect the instrument model without VISA I/O",
            ):
                run_start_session(
                    dry_run_request,
                    "immediate",
                    KEYSIGHT_34461A_PROFILE,
                    RecordingEventSink(),
                    RecordingControls([]),
                )
        preflight.assert_not_called()

        simulate_request = make_start_request(resource="SIM::34461A", simulate=True)
        operations: list[str] = []
        with patch("meters_tool_core.start_resolution.VisaInstrument.preflight_idn") as preflight:
            result = run_start_session(
                simulate_request,
                "immediate",
                KEYSIGHT_34461A_PROFILE,
                RecordingEventSink(),
                RecordingControls(operations),
                control_plane=NoOpControlPlane(),
                dependencies=self._dependencies(operations),
            )

        self.assertTrue(result.ok)
        preflight.assert_not_called()


if __name__ == "__main__":
    unittest.main()
