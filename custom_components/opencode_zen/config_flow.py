"""Config and options flows."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_API_KEY
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from . import OpenCodeZenConfigEntry, async_validate_api_key
from .const import (
    CONF_AUTO_FALLBACK, CONF_CONTINUE_CONVERSATION, CONF_FALLBACK_MODEL,
    CONF_MODEL, CONF_SYSTEM_PROMPT,
    DEFAULT_AUTO_FALLBACK, DEFAULT_MODEL, DOMAIN,
)


class OpenCodeZenConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            key = user_input[CONF_API_KEY].strip()
            if not key.startswith("oc_sk_"):
                error = "invalid_key_format"
            else:
                error = await async_validate_api_key(
                    async_get_clientsession(self.hass), key
                )
            if error is None:
                return self.async_create_entry(
                    title="OpenCode AI", data={CONF_API_KEY: key}
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD)
            )}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: OpenCodeZenConfigEntry,
    ) -> OpenCodeZenOptionsFlow:
        return OpenCodeZenOptionsFlow()


class OpenCodeZenOptionsFlow(OptionsFlow):
    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        options = self.config_entry.options
        continue_followup = options.get(CONF_CONTINUE_CONVERSATION, False)
        schema = vol.Schema({
            vol.Required(
                CONF_MODEL, default=options.get(CONF_MODEL, DEFAULT_MODEL)
            ): TextSelector(),
            vol.Required(
                CONF_AUTO_FALLBACK,
                default=options.get(CONF_AUTO_FALLBACK, DEFAULT_AUTO_FALLBACK),
            ): BooleanSelector(),
            vol.Optional(
                CONF_FALLBACK_MODEL,
                default=options.get(CONF_FALLBACK_MODEL, DEFAULT_MODEL),
            ): TextSelector(),
            vol.Optional(
                CONF_CONTINUE_CONVERSATION, default=continue_followup
            ): BooleanSelector(),
            vol.Optional(
                CONF_SYSTEM_PROMPT,
                default=options.get(CONF_SYSTEM_PROMPT, ""),
            ): TextSelector(TextSelectorConfig(multiline=True)),
        })
        return self.async_show_form(step_id="init", data_schema=schema)
