"""Set up Lumantir from the UI: your key, your country and, if you like, a region to follow."""
from __future__ import annotations

import hashlib
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AuthError, LumantirApi, LumantirError, RateLimitError
from .const import (CONF_API_KEY, CONF_COUNTRY, CONF_REGION, CONF_SCAN_MINUTES, DEFAULT_SCAN_MINUTES, DOMAIN,
                    KEY_URL, MAX_SCAN_MINUTES, MIN_SCAN_MINUTES, NAME)


class LumantirConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        if user_input is not None:
            key = str(user_input.get(CONF_API_KEY) or "").strip()
            country = str(user_input.get(CONF_COUNTRY) or "").strip()
            region = str(user_input.get(CONF_REGION) or "").strip()
            api = LumantirApi(async_get_clientsession(self.hass), key)
            try:
                await api.world()  # one request: proves the key works
            except AuthError:
                errors["base"] = "invalid_auth"
            except RateLimitError:
                errors["base"] = "rate_limited"
            except LumantirError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(hashlib.sha256(f"{key}|{country}|{region}".lower().encode()).hexdigest()[:20])
                self._abort_if_unique_id_configured()
                title = f"{NAME} · {country or region or 'World'}"
                return self.async_create_entry(title=title, data={CONF_API_KEY: key, CONF_COUNTRY: country, CONF_REGION: region})

        defaults = user_input or {}
        schema = vol.Schema({
            vol.Required(CONF_API_KEY, default=defaults.get(CONF_API_KEY, "")): str,
            vol.Optional(CONF_COUNTRY, default=defaults.get(CONF_COUNTRY, self.hass.config.country or "")): str,
            vol.Optional(CONF_REGION, default=defaults.get(CONF_REGION, "")): str,
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors,
                                    description_placeholders={"key_url": KEY_URL})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> "LumantirOptionsFlow":
        return LumantirOptionsFlow(config_entry)


class LumantirOptionsFlow(config_entries.OptionsFlow):
    def __init__(self, entry: config_entries.ConfigEntry) -> None:
        self._entry = entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        current = self._entry.options.get(CONF_SCAN_MINUTES, DEFAULT_SCAN_MINUTES)
        schema = vol.Schema({
            vol.Required(CONF_SCAN_MINUTES, default=current):
                vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_MINUTES, max=MAX_SCAN_MINUTES)),
        })
        return self.async_show_form(step_id="init", data_schema=schema)
