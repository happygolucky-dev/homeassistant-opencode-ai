"""OpenCode Zen integration."""
from __future__ import annotations

import aiohttp
from aiohttp import ClientSession

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

OpenCodeZenConfigEntry = ConfigEntry[ClientSession]
ZEN_MODELS_URL = "https://opencode.ai/inference/v1/models"
PLATFORMS = (Platform.CONVERSATION,)


async def async_validate_api_key(session: ClientSession, key: str) -> str | None:
    """Return a config-flow error key, or None when the key is valid."""
    try:
        async with session.get(
            ZEN_MODELS_URL, headers={"Authorization": f"Bearer {key}"},
            timeout=aiohttp.ClientTimeout(total=10), allow_redirects=False,
        ) as response:
            if response.status == 200:
                return None
            return "invalid_auth" if response.status in (401, 403) else "cannot_connect"
    except (aiohttp.ClientError, TimeoutError):
        return "cannot_connect"


async def async_setup_entry(hass: HomeAssistant, entry: OpenCodeZenConfigEntry) -> bool:
    entry.runtime_data = async_get_clientsession(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: OpenCodeZenConfigEntry
) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
