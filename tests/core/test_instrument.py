from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from meters_tool_core.instrument import (
    ASRL_VERIFY_TIMEOUT_MS,
    InstrumentError,
    VisaInstrument,
    is_asrl_resource,
    is_pyvisa_timeout_error,
)
from meters_tool_core.models import InstrumentConfig, Transport


class FakeVisaSession:
    def __init__(self):
        self.timeout = None
        self.writes: list[str] = []
        self.closed = False
        self.cleared = False
        self.read_termination = None
        self.write_termination = None
        self.idn_response = " Keysight Technologies,34461A,MY123,1.0 \n"
        self.query_response = " Keysight Technologies,34461A,MY123,1.0 \n"
        self.status_byte = 32
        self.control_ren_calls: list[int] = []
        self.fail_query = False
        self.fail_query_exception: Exception | None = None
        self.fail_clear = False
        self.fail_writes: set[str] = set()
        self.fail_control_ren_modes: set[int] = set()

    def write(self, command: str) -> None:
        if command in self.fail_writes:
            raise RuntimeError(f"write failed: {command}")
        self.writes.append(command)

    def query(self, command: str) -> str:
        if self.fail_query:
            if self.fail_query_exception is not None:
                raise self.fail_query_exception
            raise RuntimeError("query failed")
        self.writes.append(f"query:{command}")
        if command == "*IDN?":
            return self.idn_response
        return self.query_response

    def read_stb(self) -> int:
        return self.status_byte

    def clear(self) -> None:
        if self.fail_clear:
            raise RuntimeError("clear failed")
        self.cleared = True

    def control_ren(self, mode: int) -> None:
        self.control_ren_calls.append(mode)
        if mode in self.fail_control_ren_modes:
            raise RuntimeError(f"control_ren failed: {mode}")

    def close(self) -> None:
        self.closed = True


class FakeResourceManager:
    def __init__(self, resources=("USB::FAKE",), session: FakeVisaSession | None = None):
        self.resources = resources
        self.session = session or FakeVisaSession()
        self.opened_resources: list[str] = []
        self.open_calls: list[tuple[str, dict]] = []
        self.closed = False

    def list_resources(self):
        return self.resources

    def open_resource(self, resource: str, **kwargs):
        self.opened_resources.append(resource)
        self.open_calls.append((resource, kwargs))
        return self.session

    def close(self) -> None:
        self.closed = True


class FailingListResourceManager(FakeResourceManager):
    def list_resources(self):
        raise RuntimeError("list failed")


class FakeVisaIOError(Exception):
    def __init__(self, error_code: int) -> None:
        super().__init__(f"visa error {error_code}")
        self.error_code = error_code


class VisaInstrumentStaticTests(unittest.TestCase):
    def test_instrument_config_accepts_visa_library(self):
        config = InstrumentConfig(resource_string="USB::FAKE", visa_library="@py")

        self.assertEqual("@py", config.visa_library)

    def test_pyvisa_unavailable_raises_instrument_error(self):
        with patch("meters_tool_core.instrument.pyvisa", None):
            with self.assertRaisesRegex(
                InstrumentError,
                r'pyvisa is not installed\. Run: uv pip install -e "\.\[dev\]"',
            ):
                VisaInstrument.list_resources()

    def test_list_resources_injected_factory_works_without_pyvisa_and_closes(self):
        rm = FakeResourceManager(resources=("USB::A", "TCPIP::B"))

        with patch("meters_tool_core.instrument.pyvisa", None):
            resources = VisaInstrument.list_resources(resource_manager_factory=lambda: rm)

        self.assertEqual(["USB::A", "TCPIP::B"], resources)
        self.assertTrue(rm.closed)

    def test_list_resources_injected_factory_closes_when_listing_fails(self):
        rm = FailingListResourceManager()

        with patch("meters_tool_core.instrument.pyvisa", None):
            with self.assertRaisesRegex(RuntimeError, "list failed"):
                VisaInstrument.list_resources(resource_manager_factory=lambda: rm)

        self.assertTrue(rm.closed)

    def test_list_resources_returns_list_and_closes_resource_manager(self):
        rm = FakeResourceManager(resources=("USB::A", "TCPIP::B"))
        fake_pyvisa = SimpleNamespace(ResourceManager=lambda *_args: rm)

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            resources = VisaInstrument.list_resources()

        self.assertEqual(["USB::A", "TCPIP::B"], resources)
        self.assertTrue(rm.closed)

    def test_list_resources_passes_visa_library_to_resource_manager(self):
        rm = FakeResourceManager(resources=("TCPIP::A",))
        calls: list[tuple[str, ...]] = []

        def resource_manager(*args):
            calls.append(args)
            return rm

        fake_pyvisa = SimpleNamespace(ResourceManager=resource_manager)

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            resources = VisaInstrument.list_resources(visa_library="@py")

        self.assertEqual(["TCPIP::A"], resources)
        self.assertEqual([("@py",)], calls)
        self.assertTrue(rm.closed)

    def test_list_resources_normalizes_blank_visa_library_to_default(self):
        rm = FakeResourceManager(resources=("USB::A",))
        calls: list[tuple[str, ...]] = []

        def resource_manager(*args):
            calls.append(args)
            return rm

        fake_pyvisa = SimpleNamespace(ResourceManager=resource_manager)

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            resources = VisaInstrument.list_resources(visa_library="   ")

        self.assertEqual(["USB::A"], resources)
        self.assertEqual([("@ivi",)], calls)
        self.assertTrue(rm.closed)

    def test_list_resources_factory_takes_priority_over_visa_library(self):
        rm = FakeResourceManager(resources=("USB::A",))
        calls: list[tuple[str, ...]] = []
        fake_pyvisa = SimpleNamespace(ResourceManager=lambda *args: calls.append(args))

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            resources = VisaInstrument.list_resources(
                resource_manager_factory=lambda: rm,
                visa_library="@py",
            )

        self.assertEqual(["USB::A"], resources)
        self.assertEqual([], calls)
        self.assertTrue(rm.closed)

    def test_asrl_resource_detector_is_case_insensitive(self):
        self.assertTrue(is_asrl_resource("ASRL6::INSTR"))
        self.assertTrue(is_asrl_resource("asrl6::instr"))
        self.assertFalse(is_asrl_resource("USB0::FAKE"))

    def test_verify_resource_queries_only_idn_and_closes(self):
        session = FakeVisaSession()
        rm = FakeResourceManager(session=session)
        fake_pyvisa = SimpleNamespace(ResourceManager=lambda *_args: rm)

        with (
            patch("meters_tool_core.instrument.pyvisa", fake_pyvisa),
            patch.object(VisaInstrument, "_release_session_to_local") as mock_release,
        ):
            ok, detail = VisaInstrument.verify_resource("USB::FAKE", timeout_ms=1234)

        self.assertTrue(ok)
        self.assertEqual("Keysight Technologies,34461A,MY123,1.0", detail)
        self.assertEqual(1234, session.timeout)
        self.assertEqual(["query:*IDN?"], session.writes)
        self.assertFalse(session.cleared)
        self.assertEqual([], session.control_ren_calls)
        mock_release.assert_not_called()
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)

    def test_preflight_idn_queries_only_idn_and_closes(self):
        session = FakeVisaSession()
        rm = FakeResourceManager(session=session)
        fake_pyvisa = SimpleNamespace(ResourceManager=lambda *_args: rm)

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            idn = VisaInstrument.preflight_idn("USB::FAKE", timeout_ms=4321)

        self.assertEqual("Keysight Technologies,34461A,MY123,1.0", idn)
        self.assertEqual(4321, session.timeout)
        self.assertEqual(["query:*IDN?"], session.writes)
        self.assertFalse(session.cleared)
        self.assertEqual([], session.control_ren_calls)
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)

    def test_verify_asrl_uses_bounded_open_and_session_timeout_without_release(self):
        session = FakeVisaSession()
        rm = FakeResourceManager(resources=("ASRL6::INSTR",), session=session)
        fake_pyvisa = SimpleNamespace(ResourceManager=lambda *_args: rm)

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            ok, detail = VisaInstrument.verify_resource("ASRL6::INSTR", timeout_ms=9999)

        self.assertTrue(ok)
        self.assertEqual("Keysight Technologies,34461A,MY123,1.0", detail)
        self.assertEqual([("ASRL6::INSTR", {"open_timeout": ASRL_VERIFY_TIMEOUT_MS})], rm.open_calls)
        self.assertEqual(ASRL_VERIFY_TIMEOUT_MS, session.timeout)
        self.assertEqual(["query:*IDN?"], session.writes)
        self.assertFalse(session.cleared)
        self.assertEqual([], session.control_ren_calls)
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)

    def test_verify_asrl_applies_serial_termination_options(self):
        session = FakeVisaSession()
        rm = FakeResourceManager(resources=("ASRL6::INSTR",), session=session)
        fake_pyvisa = SimpleNamespace(ResourceManager=lambda *_args: rm)

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            ok, _detail = VisaInstrument.verify_resource(
                "ASRL6::INSTR",
                serial_read_termination="\r\n",
                serial_write_termination="\n",
            )

        self.assertTrue(ok)
        self.assertEqual("\r\n", session.read_termination)
        self.assertEqual("\n", session.write_termination)

    def test_verify_serial_termination_options_do_not_apply_to_usb(self):
        session = FakeVisaSession()
        rm = FakeResourceManager(session=session)
        fake_pyvisa = SimpleNamespace(ResourceManager=lambda *_args: rm)

        with (
            patch("meters_tool_core.instrument.pyvisa", fake_pyvisa),
            patch("meters_tool_core.instrument.time.sleep", return_value=None),
        ):
            ok, _detail = VisaInstrument.verify_resource(
                "USB::FAKE",
                serial_read_termination="\r\n",
                serial_write_termination="\n",
            )

        self.assertTrue(ok)
        self.assertEqual([("USB::FAKE", {})], rm.open_calls)
        self.assertIsNone(session.read_termination)
        self.assertIsNone(session.write_termination)

    def test_verify_resource_passes_visa_library_to_resource_manager(self):
        session = FakeVisaSession()
        rm = FakeResourceManager(session=session)
        calls: list[tuple[str, ...]] = []

        def resource_manager(*args):
            calls.append(args)
            return rm

        fake_pyvisa = SimpleNamespace(ResourceManager=resource_manager)

        with (
            patch("meters_tool_core.instrument.pyvisa", fake_pyvisa),
            patch("meters_tool_core.instrument.time.sleep", return_value=None),
        ):
            ok, detail = VisaInstrument.verify_resource(
                "USB::FAKE",
                timeout_ms=1234,
                visa_library="@py",
            )

        self.assertTrue(ok)
        self.assertEqual("Keysight Technologies,34461A,MY123,1.0", detail)
        self.assertEqual([("@py",)], calls)
        self.assertEqual(["USB::FAKE"], rm.opened_resources)
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)

    def test_verify_resource_injected_factory_works_without_pyvisa_and_cleans_up(self):
        session = FakeVisaSession()
        rm = FakeResourceManager(session=session)

        with (
            patch("meters_tool_core.instrument.pyvisa", None),
            patch("meters_tool_core.instrument.time.sleep", return_value=None),
        ):
            ok, detail = VisaInstrument.verify_resource(
                "USB::FAKE",
                timeout_ms=1234,
                resource_manager_factory=lambda: rm,
            )

        self.assertTrue(ok)
        self.assertEqual("Keysight Technologies,34461A,MY123,1.0", detail)
        self.assertEqual(["USB::FAKE"], rm.opened_resources)
        self.assertEqual(["query:*IDN?"], session.writes)
        self.assertFalse(session.cleared)
        self.assertEqual([], session.control_ren_calls)
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)

    def test_verify_resource_returns_failure_detail_and_cleans_up(self):
        session = FakeVisaSession()
        session.fail_query = True
        rm = FakeResourceManager(session=session)
        fake_pyvisa = SimpleNamespace(ResourceManager=lambda *_args: rm)

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            ok, detail = VisaInstrument.verify_resource("USB::FAKE")

        self.assertFalse(ok)
        self.assertIn("RuntimeError: query failed", detail)
        self.assertEqual([], session.writes)
        self.assertFalse(session.cleared)
        self.assertEqual([], session.control_ren_calls)
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)

    def test_verify_asrl_failure_returns_concise_detail_and_closes_handles(self):
        session = FakeVisaSession()
        session.fail_query = True
        rm = FakeResourceManager(resources=("ASRL6::INSTR",), session=session)
        fake_pyvisa = SimpleNamespace(ResourceManager=lambda *_args: rm)

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            ok, detail = VisaInstrument.verify_resource("ASRL6::INSTR")

        self.assertFalse(ok)
        self.assertEqual("ASRL verification failed: RuntimeError: query failed", detail)
        self.assertEqual(ASRL_VERIFY_TIMEOUT_MS, session.timeout)
        self.assertFalse(session.cleared)
        self.assertEqual([], session.control_ren_calls)
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)

    def test_verify_asrl_timeout_returns_concise_timeout_detail(self):
        session = FakeVisaSession()
        session.fail_query = True
        session.fail_query_exception = FakeVisaIOError(-1073807339)
        rm = FakeResourceManager(resources=("ASRL6::INSTR",), session=session)
        fake_pyvisa = SimpleNamespace(
            ResourceManager=lambda *_args: rm,
            errors=SimpleNamespace(VisaIOError=FakeVisaIOError),
            constants=SimpleNamespace(
                StatusCode=SimpleNamespace(error_timeout=-1073807339)
            ),
        )

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            ok, detail = VisaInstrument.verify_resource("ASRL6::INSTR")

        self.assertFalse(ok)
        self.assertEqual("ASRL verification timed out after 1000 ms", detail)
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)

    def test_verify_resource_injected_factory_failure_closes_handles(self):
        session = FakeVisaSession()
        session.fail_query = True
        rm = FakeResourceManager(session=session)

        with patch("meters_tool_core.instrument.pyvisa", None):
            ok, detail = VisaInstrument.verify_resource(
                "USB::FAKE",
                resource_manager_factory=lambda: rm,
            )

        self.assertFalse(ok)
        self.assertIn("RuntimeError: query failed", detail)
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)

    def test_verify_resource_no_factory_with_pyvisa_unavailable_raises_instrument_error(self):
        with patch("meters_tool_core.instrument.pyvisa", None):
            with self.assertRaisesRegex(
                InstrumentError,
                r'pyvisa is not installed\. Run: uv pip install -e "\.\[dev\]"',
            ):
                VisaInstrument.verify_resource("USB::FAKE")

    def test_infer_transport_detects_usb_lan_and_unknown(self):
        self.assertEqual(Transport.USB, VisaInstrument.infer_transport("USB0::FAKE"))
        self.assertEqual(Transport.LAN, VisaInstrument.infer_transport("TCPIP0::FAKE"))
        self.assertIsNone(VisaInstrument.infer_transport("GPIB0::1::INSTR"))

    def test_pyvisa_timeout_error_classifier_accepts_timeout_status_code(self):
        fake_pyvisa = SimpleNamespace(
            errors=SimpleNamespace(VisaIOError=FakeVisaIOError),
            constants=SimpleNamespace(
                StatusCode=SimpleNamespace(error_timeout=-1073807339)
            ),
        )

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            self.assertTrue(is_pyvisa_timeout_error(FakeVisaIOError(-1073807339)))

    def test_pyvisa_timeout_error_classifier_rejects_non_timeout_and_unrelated_errors(self):
        fake_pyvisa = SimpleNamespace(
            errors=SimpleNamespace(VisaIOError=FakeVisaIOError),
            constants=SimpleNamespace(
                StatusCode=SimpleNamespace(error_timeout=-1073807339)
            ),
        )

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            self.assertFalse(is_pyvisa_timeout_error(FakeVisaIOError(-1)))
            self.assertFalse(is_pyvisa_timeout_error(TimeoutError("overall wait")))
            self.assertFalse(is_pyvisa_timeout_error(RuntimeError("other")))


class VisaInstrumentInstanceTests(unittest.TestCase):
    def make_instrument(self, session: FakeVisaSession | None = None, resource: str = "USB::FAKE"):
        rm = FakeResourceManager(session=session)
        fake_pyvisa = SimpleNamespace(ResourceManager=lambda *_args: rm)
        instrument = VisaInstrument(InstrumentConfig(resource_string=resource, timeout_ms=4321))
        return instrument, rm, fake_pyvisa

    def test_connect_opens_resource_sets_timeout_and_resets(self):
        session = FakeVisaSession()
        instrument, rm, fake_pyvisa = self.make_instrument(session=session)

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            instrument.connect()

        self.assertEqual(["USB::FAKE"], rm.opened_resources)
        self.assertEqual(4321, session.timeout)
        self.assertEqual(["query:*IDN?", "*CLS", "*RST"], session.writes)

    def test_connect_passes_visa_library_to_resource_manager(self):
        session = FakeVisaSession()
        rm = FakeResourceManager(session=session)
        calls: list[tuple[str, ...]] = []

        def resource_manager(*args):
            calls.append(args)
            return rm

        fake_pyvisa = SimpleNamespace(ResourceManager=resource_manager)
        instrument = VisaInstrument(
            InstrumentConfig(
                resource_string="USB::FAKE",
                timeout_ms=4321,
                visa_library="@py",
            )
        )

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            instrument.connect()

        self.assertEqual([("@py",)], calls)
        self.assertEqual(["USB::FAKE"], rm.opened_resources)
        self.assertEqual(["query:*IDN?", "*CLS", "*RST"], session.writes)

    def test_connect_normalizes_blank_visa_library_to_default(self):
        session = FakeVisaSession()
        rm = FakeResourceManager(session=session)
        calls: list[tuple[str, ...]] = []

        def resource_manager(*args):
            calls.append(args)
            return rm

        fake_pyvisa = SimpleNamespace(ResourceManager=resource_manager)
        instrument = VisaInstrument(
            InstrumentConfig(
                resource_string="USB::FAKE",
                timeout_ms=4321,
                visa_library="",
            )
        )

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            instrument.connect()

        self.assertEqual([("@ivi",)], calls)
        self.assertEqual(["USB::FAKE"], rm.opened_resources)

    def test_connect_accepts_idn_matching_expected_model(self):
        cases = [
            ("34461A", "Keysight Technologies,34461A,MY123,1.0"),
            ("34460A", "Keysight Technologies,34460A,MY123,1.0"),
        ]
        for expected_model, idn in cases:
            with self.subTest(expected_model=expected_model):
                session = FakeVisaSession()
                session.idn_response = idn
                rm = FakeResourceManager(session=session)
                instrument = VisaInstrument(
                    InstrumentConfig(
                        resource_string="USB::FAKE",
                        timeout_ms=4321,
                        expected_model=expected_model,
                    ),
                    resource_manager_factory=lambda: rm,
                )

                with patch("meters_tool_core.instrument.pyvisa", None):
                    instrument.connect()

                self.assertEqual(["query:*IDN?", "*CLS", "*RST"], session.writes)

    def test_connect_rejects_idn_mismatching_expected_model(self):
        cases = [
            ("34461A", "Keysight Technologies,34460A,MY123,1.0"),
            ("34460A", "Keysight Technologies,34461A,MY123,1.0"),
        ]
        for expected_model, idn in cases:
            with self.subTest(expected_model=expected_model):
                session = FakeVisaSession()
                session.idn_response = idn
                rm = FakeResourceManager(session=session)
                instrument = VisaInstrument(
                    InstrumentConfig(
                        resource_string="USB::FAKE",
                        timeout_ms=4321,
                        expected_model=expected_model,
                    ),
                    resource_manager_factory=lambda: rm,
                )

                with patch("meters_tool_core.instrument.pyvisa", None):
                    with self.assertRaisesRegex(
                        InstrumentError,
                        f"expected Keysight/Agilent {expected_model}",
                    ):
                        instrument.connect()

                self.assertEqual(["query:*IDN?"], session.writes)
                self.assertTrue(session.closed)
                self.assertTrue(rm.closed)

    def test_connect_uses_injected_resource_manager_factory(self):
        session = FakeVisaSession()
        rm = FakeResourceManager(session=session)

        instrument = VisaInstrument(
            InstrumentConfig(resource_string="USB::FAKE", timeout_ms=4321),
            resource_manager_factory=lambda: rm,
        )

        with patch("meters_tool_core.instrument.pyvisa", None):
            instrument.connect()

        self.assertEqual(["USB::FAKE"], rm.opened_resources)
        self.assertEqual(4321, session.timeout)
        self.assertEqual(["query:*IDN?", "*CLS", "*RST"], session.writes)

    def test_connect_rejects_unsupported_idn_and_closes_without_reset(self):
        session = FakeVisaSession()
        session.idn_response = "Other Vendor,1234,MY123,1.0"
        instrument, rm, fake_pyvisa = self.make_instrument(session=session)

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            with self.assertRaisesRegex(InstrumentError, "unsupported instrument identity"):
                instrument.connect()

        self.assertEqual(["query:*IDN?"], session.writes)
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)
        self.assertEqual("not_connected", instrument.release_to_local())

    def test_connect_closes_without_reset_when_idn_query_fails(self):
        session = FakeVisaSession()
        session.fail_query = True
        instrument, rm, fake_pyvisa = self.make_instrument(session=session)

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            with self.assertRaisesRegex(InstrumentError, "failed to validate instrument identity"):
                instrument.connect()

        self.assertEqual([], session.writes)
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)
        self.assertEqual("not_connected", instrument.release_to_local())

    def test_unconnected_operations_raise_instrument_error(self):
        instrument = VisaInstrument(InstrumentConfig(resource_string="USB::FAKE"))

        for action in (
            lambda: instrument.write("*IDN?"),
            lambda: instrument.query("*IDN?"),
            lambda: instrument.query_ascii_float("READ?"),
            lambda: instrument.read_status_byte(),
            lambda: instrument.set_timeout_ms(1000),
        ):
            with self.subTest(action=action):
                with self.assertRaisesRegex(InstrumentError, "Instrument is not connected"):
                    action()

    def test_write_query_float_timeout_status_and_close_delegate_to_session(self):
        session = FakeVisaSession()
        session.query_response = " 12.5\n"
        instrument, rm, fake_pyvisa = self.make_instrument(session=session)

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            instrument.connect()
            instrument.write("CONF:VOLT:DC AUTO")
            instrument.set_timeout_ms(2500)
            query_result = instrument.query("READ?")
            float_result = instrument.query_ascii_float("READ?")
            status_byte = instrument.read_status_byte()
            instrument.close()

        self.assertEqual("12.5", query_result)
        self.assertEqual(12.5, float_result)
        self.assertEqual(32, status_byte)
        self.assertEqual(2500, session.timeout)
        self.assertIn("CONF:VOLT:DC AUTO", session.writes)
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)

    def test_close_attempts_both_handles_when_session_close_raises(self):
        session = FakeVisaSession()
        instrument, rm, fake_pyvisa = self.make_instrument(session=session)
        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            instrument.connect()

        def failing_close() -> None:
            session.closed = True
            raise RuntimeError("injected session close failure")

        session.close = failing_close  # type: ignore[method-assign]
        with self.assertRaisesRegex(RuntimeError, "session close failure"):
            instrument.close()
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)
        self.assertEqual("not_connected", instrument.release_to_local())
        # A second close is a no-op rather than retrying dead handles.
        instrument.close()

    def test_connect_failure_is_not_masked_by_close_failure(self):
        session = FakeVisaSession()
        session.fail_query = True
        instrument, rm, fake_pyvisa = self.make_instrument(session=session)

        def failing_close() -> None:
            session.closed = True
            raise RuntimeError("injected session close failure")

        session.close = failing_close  # type: ignore[method-assign]
        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            with self.assertRaisesRegex(
                InstrumentError, "failed to validate instrument identity"
            ):
                instrument.connect()
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)

    def test_query_ascii_float_wraps_parse_failure(self):
        session = FakeVisaSession()
        session.query_response = "not-a-float"
        instrument, _rm, fake_pyvisa = self.make_instrument(session=session)

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            instrument.connect()
            with self.assertRaisesRegex(InstrumentError, "Failed to parse float"):
                instrument.query_ascii_float("READ?")

    def test_poll_system_error_and_abort_measurement_are_best_effort(self):
        session = FakeVisaSession()
        session.query_response = "+0,No error"
        instrument, _rm, fake_pyvisa = self.make_instrument(session=session)

        with patch("meters_tool_core.instrument.pyvisa", fake_pyvisa):
            instrument.connect()
            self.assertEqual("+0,No error", instrument.poll_system_error())
            self.assertTrue(instrument.abort_measurement())
            session.fail_writes.add("ABOR")
            self.assertFalse(instrument.abort_measurement())

    def test_release_to_local_returns_not_connected_without_session(self):
        instrument = VisaInstrument(InstrumentConfig(resource_string="USB::FAKE"))

        self.assertEqual("not_connected", instrument.release_to_local())

    def test_release_to_local_uses_usb_control_ren_mode_zero(self):
        session = FakeVisaSession()
        instrument, _rm, fake_pyvisa = self.make_instrument(session=session, resource="USB::FAKE")

        with (
            patch("meters_tool_core.instrument.pyvisa", fake_pyvisa),
            patch("meters_tool_core.instrument.time.sleep", return_value=None),
        ):
            instrument.connect()
            result = instrument.release_to_local()

        self.assertIn("visa_clear:ok", result)
        self.assertIn("*CLS:ok", result)
        self.assertIn("ABOR:ok", result)
        self.assertIn("SYST:LOC:ok", result)
        self.assertIn("control_ren(0):ok", result)
        self.assertEqual([0], session.control_ren_calls)

    def test_release_to_local_uses_lan_control_ren_fallback(self):
        session = FakeVisaSession()
        session.fail_control_ren_modes.add(6)
        instrument, _rm, fake_pyvisa = self.make_instrument(
            session=session,
            resource="TCPIP0::192.0.2.1::INSTR",
        )

        with (
            patch("meters_tool_core.instrument.pyvisa", fake_pyvisa),
            patch("meters_tool_core.instrument.time.sleep", return_value=None),
        ):
            instrument.connect()
            result = instrument.release_to_local()

        self.assertIn("control_ren(6):failed:RuntimeError", result)
        self.assertIn("control_ren(0):ok", result)
        self.assertEqual([6, 0], session.control_ren_calls)

    def test_cleanup_release_to_local_opens_releases_closes_and_reports(self):
        session = FakeVisaSession()
        instrument, rm, fake_pyvisa = self.make_instrument(session=session)

        with (
            patch("meters_tool_core.instrument.pyvisa", fake_pyvisa),
            patch("meters_tool_core.instrument.time.sleep", return_value=None),
        ):
            result = instrument.cleanup_release_to_local(timeout_ms=777)

        self.assertEqual(["USB::FAKE"], rm.opened_resources)
        self.assertEqual(500, session.timeout)
        self.assertIn("cleanup_open:ok", result)
        self.assertIn("SYST:LOC:ok", result)
        self.assertIn("cleanup_close:ok", result)
        self.assertIn("cleanup_rm_close:ok", result)
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)

    def test_cleanup_release_to_local_handles_unavailable_pyvisa(self):
        instrument = VisaInstrument(InstrumentConfig(resource_string="USB::FAKE"))

        with patch("meters_tool_core.instrument.pyvisa", None):
            self.assertEqual("pyvisa_unavailable", instrument.cleanup_release_to_local())
    def test_cleanup_release_to_local_with_injected_factory_and_unavailable_pyvisa(self):
        session = FakeVisaSession()
        rm = FakeResourceManager(session=session)

        instrument = VisaInstrument(
            InstrumentConfig(resource_string="USB::FAKE"),
            resource_manager_factory=lambda: rm,
        )

        with patch("meters_tool_core.instrument.pyvisa", None):
            with patch("meters_tool_core.instrument.time.sleep", return_value=None):
                result = instrument.cleanup_release_to_local(timeout_ms=777)

        self.assertEqual(["USB::FAKE"], rm.opened_resources)
        self.assertIn("cleanup_open:ok", result)
        self.assertIn("SYST:LOC:ok", result)
        self.assertIn("cleanup_close:ok", result)
        self.assertIn("cleanup_rm_close:ok", result)
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)

    def test_injected_factory_enforces_idn_validation_and_cleanup_on_failure(self):
        session = FakeVisaSession()
        session.idn_response = "Other Vendor,1234,MY123,1.0"
        rm = FakeResourceManager(session=session)

        instrument = VisaInstrument(
            InstrumentConfig(resource_string="USB::FAKE", timeout_ms=4321),
            resource_manager_factory=lambda: rm,
        )

        with patch("meters_tool_core.instrument.pyvisa", None):
            with self.assertRaisesRegex(InstrumentError, "unsupported instrument identity"):
                instrument.connect()

        self.assertEqual(["query:*IDN?"], session.writes)
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)

    def test_injected_factory_enforces_idn_query_failure_cleanup(self):
        session = FakeVisaSession()
        session.fail_query = True
        rm = FakeResourceManager(session=session)

        instrument = VisaInstrument(
            InstrumentConfig(resource_string="USB::FAKE", timeout_ms=4321),
            resource_manager_factory=lambda: rm,
        )

        with patch("meters_tool_core.instrument.pyvisa", None):
            with self.assertRaisesRegex(InstrumentError, "failed to validate instrument identity"):
                instrument.connect()

        self.assertEqual([], session.writes)
        self.assertTrue(session.closed)
        self.assertTrue(rm.closed)



if __name__ == "__main__":
    unittest.main()


def test_system_visa_is_explicit_even_when_environment_requests_py(monkeypatch):
    monkeypatch.setenv("PYVISA_LIBRARY", "@py")
    manager = Mock()
    manager.list_resources.return_value = []
    with patch("meters_tool_core.instrument.pyvisa.ResourceManager", return_value=manager) as factory:
        VisaInstrument.list_resources()
    factory.assert_called_once_with("@ivi")
    manager.close.assert_called_once()
    with patch(
        "meters_tool_core.instrument.pyvisa.ResourceManager",
        side_effect=ValueError("missing IVI"),
    ) as factory:
        with pytest.raises(ValueError, match="missing IVI"):
            VisaInstrument.list_resources()
    factory.assert_called_once_with("@ivi")
