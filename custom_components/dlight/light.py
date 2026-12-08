"""Light platform for Google dLight."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ColorMode,
    LightEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DLightConfigEntry
from .api import DLightError, clamp_brightness, clamp_color_temp
from .const import DOMAIN, MAX_COLOR_TEMP_KELVIN, MIN_COLOR_TEMP_KELVIN
from .coordinator import DLightCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DLightConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Google dLight entity from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities([DLightEntity(coordinator)])


class DLightEntity(CoordinatorEntity[DLightCoordinator], LightEntity):
    """Representation of a Google dLight desk lamp."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_icon = "mdi:lamp"
    _attr_supported_color_modes = {ColorMode.COLOR_TEMP}
    _attr_color_mode = ColorMode.COLOR_TEMP
    _attr_min_color_temp_kelvin = MIN_COLOR_TEMP_KELVIN
    _attr_max_color_temp_kelvin = MAX_COLOR_TEMP_KELVIN

    def __init__(self, coordinator: DLightCoordinator) -> None:
        super().__init__(coordinator)
        device_id = coordinator.client.device_id or "unknown"
        info = coordinator.device_info_data

        self._attr_unique_id = device_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name=f"Google dLight ({device_id})",
            manufacturer="Google",
            model=info.get("deviceModel", "GLAMP001"),
            sw_version=info.get("swVersion"),
            hw_version=info.get("hwVersion"),
        )

    @property
    def is_on(self) -> bool | None:
        """Return true if the lamp is on."""
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get("on")

    @property
    def brightness(self) -> int | None:
        """Return the brightness of this light between 0..255."""
        if not self.coordinator.data:
            return None
        pct = self.coordinator.data.get("brightness")
        if pct is None:
            return None
        return round(clamp_brightness(pct) * 255 / 100)

    @property
    def color_temp_kelvin(self) -> int | None:
        """Return the color temperature in Kelvin."""
        if not self.coordinator.data:
            return None
        color = self.coordinator.data.get("color")
        if not isinstance(color, dict):
            return None
        temp = color.get("temperature")
        return int(temp) if temp is not None else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on the lamp and/or adjust brightness and color temperature."""
        commands: list[dict[str, Any]] = []

        if ATTR_BRIGHTNESS in kwargs:
            ha_brightness = int(kwargs[ATTR_BRIGHTNESS])
            if ha_brightness <= 0:
                commands.append({"brightness": 0})
            else:
                pct = max(1, clamp_brightness(round(ha_brightness * 100 / 255)))
                if not self.is_on:
                    commands.append({"on": True})
                commands.append({"brightness": pct})
        elif not self.is_on or ATTR_COLOR_TEMP_KELVIN not in kwargs:
            commands.append({"on": True})

        if ATTR_COLOR_TEMP_KELVIN in kwargs:
            kelvin = clamp_color_temp(int(kwargs[ATTR_COLOR_TEMP_KELVIN]))
            commands.append({"color": {"temperature": kelvin}})

        try:
            await self.coordinator.client.execute(commands)
        except DLightError as err:
            raise HomeAssistantError(f"Failed to turn on Google dLight: {err}") from err

        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off the lamp."""
        try:
            await self.coordinator.client.set_power(False)
        except DLightError as err:
            raise HomeAssistantError(f"Failed to turn off Google dLight: {err}") from err

        await self.coordinator.async_request_refresh()
