"""Config flow for Google dLight integration (IP address only)."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST

from .api import DLightClient, DLightConnectionError, DLightError, DLightResponseError
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
    }
)


class DLightConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Google dLight."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step where the user provides the lamp's IP address."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            client = DLightClient(host=host)
            try:
                info = await client.discover_device_info()
                await client.query_device_states()
            except DLightConnectionError:
                errors["base"] = "cannot_connect"
            except DLightResponseError:
                errors["base"] = "invalid_response"
            except DLightError:
                errors["base"] = "unknown"
            except Exception:
                _LOGGER.exception("Unexpected error connecting to Google dLight at %s", host)
                errors["base"] = "unknown"
            else:
                device_id = info["deviceId"]
                await self.async_set_unique_id(device_id)
                self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                return self.async_create_entry(
                    title=f"Google dLight ({device_id})",
                    data={
                        CONF_HOST: host,
                        "device_id": device_id,
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allow updating the lamp's IP address."""
        errors: dict[str, str] = {}
        reconfigure_entry = self._get_reconfigure_entry()

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            client = DLightClient(host=host)
            try:
                info = await client.discover_device_info()
                await client.query_device_states()
            except DLightConnectionError:
                errors["base"] = "cannot_connect"
            except DLightResponseError:
                errors["base"] = "invalid_response"
            except Exception:
                _LOGGER.exception("Unexpected error reconfiguring Google dLight at %s", host)
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(info["deviceId"])
                self._abort_if_unique_id_mismatch()
                return self.async_update_reload_and_abort(
                    reconfigure_entry,
                    data_updates={CONF_HOST: host, "device_id": info["deviceId"]},
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_HOST, default=reconfigure_entry.data.get(CONF_HOST, "")
                    ): str,
                }
            ),
            errors=errors,
        )
