"""Security and protocol-safety unit tests for custom_components.dlight.api."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import pathlib
import struct
import sys
import types
import unittest

COMPONENT_DIR = (
    pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "dlight"
)


def _load_dlight_modules() -> tuple[types.ModuleType, types.ModuleType]:
    pkg = types.ModuleType("dlight")
    pkg.__path__ = [str(COMPONENT_DIR)]
    sys.modules["dlight"] = pkg

    loaded = []
    for name in ("const", "api"):
        spec = importlib.util.spec_from_file_location(
            f"dlight.{name}", COMPONENT_DIR / f"{name}.py"
        )
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"dlight.{name}"] = mod
        spec.loader.exec_module(mod)
        loaded.append(mod)
    return loaded[0], loaded[1]


const, api = _load_dlight_modules()


class TestDLightSecurity(unittest.IsolatedAsyncioTestCase):
    """Verify security boundaries in DLightClient and constants."""

    def test_ssid_connect_removed(self) -> None:
        """Wi-Fi credential provisioning should not be exposed."""
        self.assertFalse(hasattr(const, "COMMAND_SSID_CONNECT"))
        self.assertFalse(hasattr(api.DLightClient, "ssid_connect"))

    def test_clamping_bounds(self) -> None:
        """Out-of-bounds brightness and color temperature values are clamped."""
        self.assertEqual(api.clamp_brightness(-10), 0)
        self.assertEqual(api.clamp_brightness(150), 100)
        self.assertEqual(api.clamp_color_temp(1000), 2600)
        self.assertEqual(api.clamp_color_temp(9000), 6000)
        self.assertEqual(api.clamp_color_temp(3340), 3300)

    async def _run_with_mock_server(self, handler):
        server = await asyncio.start_server(handler, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        client = api.DLightClient("127.0.0.1", device_id="test123", port=port, timeout=2.0)
        try:
            async with server:
                return await client.query_device_states()
        finally:
            server.close()

    async def test_rejects_oversized_payload(self) -> None:
        """Responses declaring length > MAX_PAYLOAD_SIZE must fail immediately."""

        async def handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            await reader.read(4096)
            writer.write(struct.pack(">I", api.MAX_PAYLOAD_SIZE + 1))
            await writer.drain()
            writer.close()

        with self.assertRaises(api.DLightResponseError):
            await self._run_with_mock_server(handler)

    async def test_rejects_echoed_command(self) -> None:
        """Echoed request payloads must be rejected as DLightResponseError."""

        async def handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            req = await reader.read(4096)
            writer.write(struct.pack(">I", len(req)) + req)
            await writer.drain()
            writer.close()

        with self.assertRaises(api.DLightResponseError):
            await self._run_with_mock_server(handler)

    async def test_rejects_non_success_status(self) -> None:
        """Non-SUCCESS statuses must raise DLightResponseError."""

        async def handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            await reader.read(4096)
            body = json.dumps({"status": "ERROR", "states": {}}).encode("utf-8")
            writer.write(struct.pack(">I", len(body)) + body)
            await writer.drain()
            writer.close()

        with self.assertRaises(api.DLightResponseError):
            await self._run_with_mock_server(handler)


if __name__ == "__main__":
    unittest.main()
