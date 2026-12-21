from __future__ import annotations

from typing import Callable, List, Optional

from .models import (
    InstrumentConfig,
    Transport,
    find_instrument_profile_by_idn,
    resolve_instrument_profile,
)

import time

try:
    import pyvisa
except ImportError:  # pragma: no cover - resolved at runtime if pyvisa installed
    pyvisa = None


class InstrumentError(RuntimeError):
    pass


_VISA_TIMEOUT_ERROR_CODE = -1073807339
ASRL_VERIFY_TIMEOUT_MS = 1000


def _normalize_visa_library(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _create_resource_manager(visa_library: str | None = None):
    if pyvisa is None:
        raise InstrumentError('pyvisa is not installed. Run: uv pip install -e ".[dev]"')
    normalized = _normalize_visa_library(visa_library)
    if normalized is not None:
        return pyvisa.ResourceManager(normalized)
    return pyvisa.ResourceManager("@ivi")


def is_pyvisa_timeout_error(exc: Exception) -> bool:
    if pyvisa is None:
        return False

    visa_io_error_type = getattr(getattr(pyvisa, "errors", None), "VisaIOError", None)
    if visa_io_error_type is None:
        visa_io_error_type = getattr(pyvisa, "VisaIOError", None)
    if visa_io_error_type is None or not isinstance(exc, visa_io_error_type):
        return False

    error_code = getattr(exc, "error_code", None)
    timeout_code = _VISA_TIMEOUT_ERROR_CODE
    status_code = getattr(getattr(pyvisa, "constants", None), "StatusCode", None)
    if status_code is not None and hasattr(status_code, "error_timeout"):
        timeout_code = status_code.error_timeout

    return error_code == timeout_code or error_code == _VISA_TIMEOUT_ERROR_CODE


def is_asrl_resource(resource: str) -> bool:
    return str(resource).upper().startswith("ASRL")


class VisaInstrument:
    def __init__(
        self,
        config: InstrumentConfig,
        resource_manager_factory: Callable[[], object] | None = None,
    ):
        self._config = config
        self._rm = None
        self._inst = None
        self._resource_manager_factory = resource_manager_factory

    def _create_resource_manager(self):
        if self._resource_manager_factory is not None:
            return self._resource_manager_factory()
        return _create_resource_manager(self._config.visa_library)

    @staticmethod
    def list_resources(
        resource_manager_factory: Callable[[], object] | None = None,
        visa_library: str | None = None,
    ) -> List[str]:
        rm = (
            resource_manager_factory()
            if resource_manager_factory is not None
            else _create_resource_manager(visa_library)
        )
        try:
            return list(rm.list_resources())
        finally:
            try:
                rm.close()
            except Exception:
                pass

    @staticmethod
    def verify_resource(
        resource: str,
        timeout_ms: int = 1000,
        resource_manager_factory: Callable[[], object] | None = None,
        visa_library: str | None = None,
        serial_read_termination: str | None = None,
        serial_write_termination: str | None = None,
    ) -> tuple[bool, str]:
        rm = None
        inst = None
        is_asrl = is_asrl_resource(resource)
        effective_timeout_ms = ASRL_VERIFY_TIMEOUT_MS if is_asrl else timeout_ms
        try:
            rm = (
                resource_manager_factory()
                if resource_manager_factory is not None
                else _create_resource_manager(visa_library)
            )
            if is_asrl:
                inst = rm.open_resource(resource, open_timeout=ASRL_VERIFY_TIMEOUT_MS)
                if serial_read_termination is not None:
                    inst.read_termination = serial_read_termination
                if serial_write_termination is not None:
                    inst.write_termination = serial_write_termination
            else:
                inst = rm.open_resource(resource)
            inst.timeout = effective_timeout_ms
            idn_detail = str(inst.query("*IDN?")).strip()
            return True, idn_detail
        except InstrumentError:
            raise
        except Exception as exc:
            if is_asrl:
                if is_pyvisa_timeout_error(exc) or isinstance(exc, TimeoutError):
                    return False, f"ASRL verification timed out after {ASRL_VERIFY_TIMEOUT_MS} ms"
                return False, f"ASRL verification failed: {type(exc).__name__}: {exc}"
            return False, f"{type(exc).__name__}: {exc}"
        finally:
            if inst is not None:
                try:
                    inst.close()
                except Exception:
                    pass
            if rm is not None:
                try:
                    rm.close()
                except Exception:
                    pass

    @staticmethod
    def preflight_idn(
        resource: str,
        timeout_ms: int = 5000,
        resource_manager_factory: Callable[[], object] | None = None,
        visa_library: str | None = None,
    ) -> str:
        rm = None
        inst = None
        try:
            rm = (
                resource_manager_factory()
                if resource_manager_factory is not None
                else _create_resource_manager(visa_library)
            )
            inst = rm.open_resource(resource)
            inst.timeout = timeout_ms
            return str(inst.query("*IDN?")).strip()
        except InstrumentError:
            raise
        except Exception as exc:
            raise InstrumentError(
                f"failed to query instrument identity: {type(exc).__name__}"
            ) from exc
        finally:
            if inst is not None:
                try:
                    inst.close()
                except Exception:
                    pass
            if rm is not None:
                try:
                    rm.close()
                except Exception:
                    pass

    @staticmethod
    def infer_transport(resource: str) -> Optional[Transport]:
        upper = resource.upper()
        if upper.startswith("TCPIP"):
            return Transport.LAN
        if upper.startswith("USB"):
            return Transport.USB
        return None

    def connect(self) -> None:
        try:
            self._rm = self._create_resource_manager()
            self._inst = self._rm.open_resource(self._config.resource_string)
            self._inst.timeout = self._config.timeout_ms
            idn = str(self._inst.query("*IDN?")).strip()
            expected_profile = resolve_instrument_profile(self._config.expected_model)
            if not expected_profile.matches_idn(idn):
                # Model token only: the full IDN contains the
                # instrument serial number and must not enter
                # diagnostics.
                try:
                    connected_model = find_instrument_profile_by_idn(idn).model
                except ValueError:
                    connected_model = "unknown model"
                raise InstrumentError(
                    "unsupported instrument identity; expected "
                    f"Keysight/Agilent {expected_profile.model}, "
                    f"got '{connected_model}'"
                )
            self._inst.write("*CLS")
            self._inst.write("*RST")
        except InstrumentError:
            self._close_quietly()
            raise
        except Exception as exc:
            self._close_quietly()
            raise InstrumentError(
                f"failed to validate instrument identity: {type(exc).__name__}"
            ) from exc

    def write(self, command: str) -> None:
        if self._inst is None:
            raise InstrumentError("Instrument is not connected")
        self._inst.write(command)

    def set_timeout_ms(self, timeout_ms: int) -> None:
        if self._inst is None:
            raise InstrumentError("Instrument is not connected")
        self._inst.timeout = timeout_ms

    def query(self, command: str) -> str:
        if self._inst is None:
            raise InstrumentError("Instrument is not connected")
        return str(self._inst.query(command)).strip()

    def query_ascii_float(self, command: str) -> float:
        raw = self.query(command)
        try:
            return float(raw)
        except ValueError as exc:
            raise InstrumentError(f"Failed to parse float from '{raw}'") from exc

    def read_status_byte(self) -> int:
        if self._inst is None:
            raise InstrumentError("Instrument is not connected")
        return int(self._inst.read_stb())

    def close(self) -> None:
        # Both handles are closed independently: a session close that
        # raises must not skip closing the resource manager, and the
        # references are cleared either way. The first failure is
        # raised after both attempts so callers can record it.
        first_error: BaseException | None = None
        if self._inst is not None:
            inst, self._inst = self._inst, None
            try:
                inst.close()
            except BaseException as exc:
                first_error = exc
        if self._rm is not None:
            rm, self._rm = self._rm, None
            try:
                rm.close()
            except BaseException as exc:
                if first_error is None:
                    first_error = exc
        if first_error is not None:
            raise first_error

    def _close_quietly(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    def poll_system_error(self) -> str:
        # Best-effort SCPI error query for diagnostics.
        try:
            return self.query("SYST:ERR?")
        except Exception:
            return "unknown"

    def abort_measurement(self) -> bool:
        try:
            self.write("ABOR")
            return True
        except Exception:
            return False

    def release_to_local(self) -> str:
        if self._inst is None:
            return "not_connected"

        return self._release_session_to_local(self._inst)

    def cleanup_release_to_local(self, timeout_ms: int = 1000) -> str:
        if pyvisa is None and self._resource_manager_factory is None:
            return "pyvisa_unavailable"

        results: list[str] = []
        rm = None
        inst = None
        try:
            rm = self._create_resource_manager()
            inst = rm.open_resource(self._config.resource_string)
            inst.timeout = timeout_ms
            results.append("cleanup_open:ok")
            results.append(self._release_session_to_local(inst))
        except Exception as exc:
            results.append(f"cleanup_open_or_release:failed:{type(exc).__name__}")
        finally:
            if inst is not None:
                try:
                    inst.close()
                    results.append("cleanup_close:ok")
                except Exception as exc:
                    results.append(f"cleanup_close:failed:{type(exc).__name__}")
            if rm is not None:
                try:
                    rm.close()
                    results.append("cleanup_rm_close:ok")
                except Exception as exc:
                    results.append(f"cleanup_rm_close:failed:{type(exc).__name__}")
        return ", ".join(results)

    def _release_session_to_local(self, inst) -> str:  # noqa: ANN001

        results: list[str] = []
        # Clear pending bus state before issuing release commands.
        try:
            inst.clear()
            results.append("visa_clear:ok")
        except Exception as exc:
            results.append(f"visa_clear:failed:{type(exc).__name__}")

        try:
            inst.timeout = 500
        except Exception:
            pass

        try:
            inst.write("*CLS")
            inst.write("*WAI")
            results.append("*CLS:ok")
        except Exception as exc:
            results.append(f"*CLS:failed:{type(exc).__name__}")

        for command in ("ABOR", "SYST:LOC"):
            try:
                inst.write(command)
                results.append(f"{command}:ok")
                if command == "SYST:LOC":
                    time.sleep(0.5)
            except Exception as exc:
                results.append(f"{command}:failed:{type(exc).__name__}")

        control_ren = getattr(inst, "control_ren", None)
        if callable(control_ren):
            # USB-TMC generally supports mode 0; LAN/GPIB-like paths may need mode 6 fallback.
            transport = VisaInstrument.infer_transport(self._config.resource_string)
            modes_to_try = (0,) if transport == Transport.USB else (6, 0)
            for mode in modes_to_try:
                try:
                    control_ren(mode)
                    results.append(f"control_ren({mode}):ok")
                    break
                except Exception as exc:
                    results.append(f"control_ren({mode}):failed:{type(exc).__name__}")
        else:
            results.append("control_ren:unavailable")

        return ", ".join(results)

    @property
    def resource_id(self) -> str:
        return self._config.resource_string
