"""DataUpdateCoordinator for Google dLight."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import DLightClient, DLightError
from .const import DOMAIN, SCAN_INTERVAL_SECONDS

_LOGGER = logging.getLogger(__name__)


class DLightCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls Google dLight state over local TCP."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: DLightClient,
        device_info: dict[str, Any],
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{client.device_id}",
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
        )
        self.client = client
        self.device_info_data = device_info

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch the latest lamp state."""
        try:
            return await self.client.query_device_states()
        except DLightError as err:
            raise UpdateFailed(f"Error communicating with dLight: {err}") from err
