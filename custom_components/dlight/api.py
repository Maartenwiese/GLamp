"""Async TCP/UDP client for local Google dLight (GLAMP001) control."""

from __future__ import annotations

import asyncio
import json
import secrets
import socket
import struct
import time
from typing import Any

from .const import (
    COLOR_TEMP_STEP_KELVIN,
    COMMAND_EXECUTE,
    COMMAND_QUERY_DEVICE_INFO,
    COMMAND_QUERY_DEVICE_STATES,
    COMMAND_SSID_CONNECT,
    DEFAULT_TCP_PORT,
    DEFAULT_TIMEOUT,
    DEFAULT_UDP_DISCOVERY_PORT,
    DEFAULT_UDP_RESPONSE_PORT,
    MAX_BRIGHTNESS_PCT,
    MAX_COLOR_TEMP_KELVIN,
    MIN_BRIGHTNESS_PCT,
    MIN_COLOR_TEMP_KELVIN,
    STATUS_SUCCESS,
    UDP_DISCOVERY_PAYLOAD,
)

MAX_PAYLOAD_SIZE = 16 * 1024


class DLightError(Exception):
    """Base exception for dLight communication errors."""


class DLightConnectionError(DLightError):
    """Raised when connecting to or communicating with the lamp fails."""


class DLightResponseError(DLightError):
    """Raised when the lamp returns an invalid or error response."""


def clamp_brightness(value: int) -> int:
    """Clamp brightness percentage to [0, 100]."""
    return max(MIN_BRIGHTNESS_PCT, min(MAX_BRIGHTNESS_PCT, int(value)))


def clamp_color_temp(kelvin: int) -> int:
    """Clamp color temperature to [2600, 6000] and snap to 100K steps."""
    clamped = max(MIN_COLOR_TEMP_KELVIN, min(MAX_COLOR_TEMP_KELVIN, int(kelvin)))
    stepped = round(clamped / COLOR_TEMP_STEP_KELVIN) * COLOR_TEMP_STEP_KELVIN
    return max(MIN_COLOR_TEMP_KELVIN, min(MAX_COLOR_TEMP_KELVIN, stepped))


class _UDPDiscoveryProtocol(asyncio.DatagramProtocol):
    """Receives a single UDP discovery response from the target IP."""

    def __init__(self, target_ip: str, future: asyncio.Future[dict[str, Any]]) -> None:
        self._target_ip = target_ip
        self._future = future

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if addr[0] != self._target_ip or self._future.done():
            return
        try:
            payload = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as err:
            self._future.set_exception(
                DLightResponseError(f"Invalid UDP discovery JSON from {addr[0]}: {err}")
            )
            return
        if isinstance(payload, dict) and payload.get("deviceId"):
            self._future.set_result(payload)


class DLightClient:
    """Async client for communicating with a single Google dLight over LAN."""

    def __init__(
        self,
        host: str,
        device_id: str | None = None,
        port: int = DEFAULT_TCP_PORT,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.host = host
        self.device_id = device_id
        self.port = port
        self.timeout = timeout
        self._lock = asyncio.Lock()

    @staticmethod
    def _generate_command_id() -> str:
        return f"{int(time.time() * 1000)}_{secrets.token_hex(4)}"

    async def discover_device_info(self) -> dict[str, Any]:
        """Discover deviceId and hardware/software metadata from the lamp's IP."""
        loop = asyncio.get_running_loop()
        future: asyncio.Future[dict[str, Any]] = loop.create_future()

        transport: asyncio.DatagramTransport | None = None
        send_sock: socket.socket | None = None
        try:
            transport, _ = await loop.create_datagram_endpoint(
                lambda: _UDPDiscoveryProtocol(self.host, future),
                local_addr=("0.0.0.0", DEFAULT_UDP_RESPONSE_PORT),
            )
            send_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            send_sock.sendto(UDP_DISCOVERY_PAYLOAD, (self.host, DEFAULT_UDP_DISCOVERY_PORT))
            info = await asyncio.wait_for(future, timeout=self.timeout)
            self.device_id = info["deviceId"]
            return info
        except (OSError, asyncio.TimeoutError, DLightError):
            # Fallback for SoftAP mode where UDP discovery may not respond.
            return await self.query_device_info(device_id=self.device_id or "")
        finally:
            if send_sock is not None:
                send_sock.close()
            if transport is not None:
                transport.close()

    async def _send_command(
        self,
        command_type: str,
        commands: list[dict[str, Any]] | None = None,
        extra_fields: dict[str, Any] | None = None,
        device_id: str | None = None,
    ) -> dict[str, Any]:
        resolved_id = device_id if device_id is not None else self.device_id
        if resolved_id is None:
            raise DLightConnectionError("device_id is not set; run discover_device_info() first.")

        payload: dict[str, Any] = {
            "commandId": self._generate_command_id(),
            "deviceId": resolved_id,
            "commandType": command_type,
        }
        if commands is not None:
            payload["commands"] = commands
        if extra_fields:
            payload.update(extra_fields)

        raw_request = json.dumps(payload).encode("utf-8")

        async with self._lock:
            writer: asyncio.StreamWriter | None = None
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port),
                    timeout=self.timeout,
                )
                writer.write(raw_request)
                await asyncio.wait_for(writer.drain(), timeout=self.timeout)

                header = await asyncio.wait_for(reader.readexactly(4), timeout=self.timeout)
                length = struct.unpack(">I", header)[0]
                if length > MAX_PAYLOAD_SIZE:
                    raise DLightResponseError(f"Response payload too large: {length} bytes")
                if length == 0:
                    return {"status": STATUS_SUCCESS}

                body = await asyncio.wait_for(reader.readexactly(length), timeout=self.timeout)
            except (asyncio.TimeoutError, OSError, asyncio.IncompleteReadError) as err:
                raise DLightConnectionError(
                    f"Failed communicating with dLight at {self.host}:{self.port}: {err}"
                ) from err
            finally:
                if writer is not None:
                    writer.close()
                    try:
                        await writer.wait_closed()
                    except OSError:
                        pass

        try:
            response: dict[str, Any] = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as err:
            raise DLightResponseError(f"Invalid JSON response from dLight: {err}") from err

        if response == payload:
            raise DLightResponseError("Lamp echoed command back (unrecognized command or deviceId)")

        if response.get("status") != STATUS_SUCCESS:
            raise DLightResponseError(f"dLight returned error status: {response.get('status')}")

        return response

    async def query_device_info(self, device_id: str | None = None) -> dict[str, Any]:
        """Query device model, hardware version, and firmware version."""
        response = await self._send_command(COMMAND_QUERY_DEVICE_INFO, device_id=device_id)
        if response.get("deviceId"):
            self.device_id = response["deviceId"]
        return response

    async def query_device_states(self) -> dict[str, Any]:
        """Query current power, brightness, and color temperature states."""
        response = await self._send_command(COMMAND_QUERY_DEVICE_STATES)
        states = response.get("states")
        if not isinstance(states, dict):
            raise DLightResponseError("Missing 'states' object in QUERY_DEVICE_STATES response")
        return states

    async def execute(self, commands: list[dict[str, Any]]) -> dict[str, Any]:
        """Execute one or more control commands on the lamp."""
        return await self._send_command(COMMAND_EXECUTE, commands=commands)

    async def set_power(self, on: bool) -> dict[str, Any]:
        """Turn the lamp on or off."""
        return await self.execute([{"on": bool(on)}])

    async def set_brightness(self, brightness: int) -> dict[str, Any]:
        """Set brightness percentage (0-100)."""
        return await self.execute([{"brightness": clamp_brightness(brightness)}])

    async def set_color_temperature(self, kelvin: int) -> dict[str, Any]:
        """Set color temperature in Kelvin (2600-6000, 100K steps)."""
        return await self.execute([{"color": {"temperature": clamp_color_temp(kelvin)}}])

    async def ssid_connect(self, ssid: str, password: str) -> dict[str, Any]:
        """Provision Wi-Fi credentials on the lamp."""
        return await self._send_command(
            COMMAND_SSID_CONNECT,
            extra_fields={"ssid": ssid, "password": password},
        )
