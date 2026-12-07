"""Google dLight Home Assistant integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .api import DLightClient, DLightError
from .coordinator import DLightCoordinator

PLATFORMS: list[Platform] = [Platform.LIGHT]

DLightConfigEntry = ConfigEntry[DLightCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: DLightConfigEntry) -> bool:
    """Set up Google dLight from a config entry."""
    host: str = entry.data[CONF_HOST]
    device_id: str | None = entry.data.get("device_id")

    client = DLightClient(host=host, device_id=device_id)
    try:
        if device_id:
            device_info = await client.query_device_info()
        else:
            device_info = await client.discover_device_info()
    except DLightError as err:
        raise ConfigEntryNotReady(f"Unable to connect to dLight at {host}: {err}") from err

    coordinator = DLightCoordinator(hass=hass, client=client, device_info=device_info)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DLightConfigEntry) -> bool:
    """Unload a Google dLight config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
