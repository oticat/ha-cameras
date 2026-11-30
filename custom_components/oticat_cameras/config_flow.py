"""Config flow: one relay, one token, and nothing else.

The token is a relay-scoped viewer token — the same credential the cameras page mints for its own
server-side proxy. It is checked by the relay's signature, so this side never needs a dom.oti.cat
session: Home Assistant talks to the relay directly, and a relay that is deleted or replaced is
reconfigured here with the new one's token.

Everything that describes a camera (its RTSP path, its brand, its retention) is set on
dom.oti.cat/cameras, where the add dialog, the brand picker and the identification probe live.
"""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import urlparse

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_NAME,
    CONF_PICTURES,
    CONF_SCAN_INTERVAL,
    CONF_TOKEN,
    CONF_URL,
    DEFAULT_PICTURES,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)

TIMEOUT = aiohttp.ClientTimeout(total=20)


async def _validate(hass: HomeAssistant, url: str, token: str) -> str | None:
    """Ask the relay for its cameras. Returns an error key, or None when the token works."""
    session = async_get_clientsession(hass)
    try:
        async with session.get(
            f"{url}/cameras", headers={"X-View-Token": token}, timeout=TIMEOUT
        ) as res:
            if res.status in (401, 403):
                return "invalid_auth"
            if res.status != 200:
                return "cannot_connect"
            body = await res.json(content_type=None)
    except (aiohttp.ClientError, asyncio.TimeoutError):
        return "cannot_connect"
    # A camera relay answers {"cameras": [...], "throughput": {...}}. Anything else on that address
    # is some other service that happens to accept the request.
    if not isinstance(body, dict) or "cameras" not in body:
        return "invalid_relay"
    return None


def _user_schema(data: dict[str, Any] | None = None) -> vol.Schema:
    data = data or {}
    return vol.Schema(
        {
            vol.Required(CONF_URL, default=data.get(CONF_URL, "")): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
            ),
            vol.Required(CONF_TOKEN, default=data.get(CONF_TOKEN, "")): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
            ),
            vol.Optional(CONF_NAME, default=data.get(CONF_NAME, "")): selector.TextSelector(),
        }
    )


def _normalise(user_input: dict[str, Any]) -> dict[str, Any]:
    return {
        CONF_URL: str(user_input[CONF_URL]).strip().rstrip("/"),
        CONF_TOKEN: str(user_input[CONF_TOKEN]).strip(),
        CONF_NAME: str(user_input.get(CONF_NAME) or "").strip(),
    }


class CamerasConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            flat = _normalise(user_input)
            if not flat[CONF_URL]:
                return self.async_show_form(
                    step_id="user", data_schema=_user_schema(flat), errors={"base": "cannot_connect"}
                )
            error = await _validate(self.hass, flat[CONF_URL], flat[CONF_TOKEN])
            if error is None:
                await self.async_set_unique_id(flat[CONF_URL].lower())
                self._abort_if_unique_id_configured()
                host = urlparse(flat[CONF_URL]).hostname or "Oticat Cameras"
                return self.async_create_entry(
                    title=flat[CONF_NAME] or host,
                    data={CONF_URL: flat[CONF_URL], CONF_TOKEN: flat[CONF_TOKEN]},
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="user", data_schema=_user_schema(user_input), errors=errors
        )

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """The relay refused the token: ask for a new one, keeping the address."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            token = str(user_input[CONF_TOKEN]).strip()
            error = await _validate(self.hass, str(entry.data[CONF_URL]), token)
            if error is None:
                return self.async_update_reload_and_abort(
                    entry, data={**entry.data, CONF_TOKEN: token}
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_TOKEN): selector.TextSelector(
                        selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                    )
                }
            ),
            description_placeholders={"url": str(entry.data[CONF_URL])},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Move the entry to a new relay, or replace a token by hand."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            flat = _normalise(user_input)
            error = await _validate(self.hass, flat[CONF_URL], flat[CONF_TOKEN])
            if error is None:
                return self.async_update_reload_and_abort(
                    entry,
                    data={CONF_URL: flat[CONF_URL], CONF_TOKEN: flat[CONF_TOKEN]},
                    title=flat[CONF_NAME] or entry.title,
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_user_schema({**entry.data, CONF_NAME: entry.title}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return CamerasOptionsFlow()


class CamerasOptionsFlow(OptionsFlow):
    """How often to poll, and whether to draw still pictures."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                data={
                    CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                    CONF_PICTURES: bool(user_input[CONF_PICTURES]),
                }
            )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=self.config_entry.options.get(
                            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                        ),
                    ): selector.NumberSelector(
                        selector.NumberSelectorConfig(
                            min=5,
                            max=300,
                            step=5,
                            unit_of_measurement="s",
                            mode=selector.NumberSelectorMode.BOX,
                        )
                    ),
                    vol.Required(
                        CONF_PICTURES,
                        default=self.config_entry.options.get(CONF_PICTURES, DEFAULT_PICTURES),
                    ): selector.BooleanSelector(),
                }
            ),
        )
