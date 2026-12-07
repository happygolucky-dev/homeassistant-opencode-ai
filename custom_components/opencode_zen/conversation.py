"""OpenCode Zen Assist conversation entity."""

from __future__ import annotations

import json
from typing import Any, Literal

import aiohttp
import probatio

from homeassistant.components import conversation
from homeassistant.const import CONF_API_KEY, MATCH_ALL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import llm
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.json import json_dumps

from . import OpenCodeZenConfigEntry
from .const import (
    CONF_AUTO_FALLBACK,
    CONF_FALLBACK_MODEL,
    CONF_MODEL,
    CONF_SYSTEM_PROMPT,
    DEFAULT_AUTO_FALLBACK,
    DEFAULT_MODEL,
    DOMAIN,
    FALLBACK_STATUSES,
    MAX_TOOL_ITERATIONS,
    ZEN_CHAT_COMPLETIONS_URL,
)


class OpenCodeZenAPIError(Exception):
    def __init__(self, status: int) -> None:
        super().__init__(f"OpenCode Zen returned HTTP {status}")
        self.status = status


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenCodeZenConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([OpenCodeZenConversationEntity(entry)])


class OpenCodeZenConversationEntity(
    conversation.ConversationEntity,
    conversation.AbstractConversationAgent,
):
    """Chat with OpenCode Zen using Home Assistant's Assist tools."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_features = conversation.ConversationEntityFeature.CONTROL

    def __init__(self, entry: OpenCodeZenConfigEntry) -> None:
        self.entry = entry
        self._attr_unique_id = entry.entry_id

    @property
    def supported_languages(self) -> list[str] | Literal["*"]:
        """Support all languages accepted by the selected model."""
        return MATCH_ALL

    async def async_added_to_hass(self) -> None:
        """Register as the config entry's conversation agent."""
        await super().async_added_to_hass()
        conversation.async_set_agent(self.hass, self.entry, self)

    async def async_will_remove_from_hass(self) -> None:
        """Unregister the conversation agent."""
        conversation.async_unset_agent(self.hass, self.entry)
        await super().async_will_remove_from_hass()

    async def _async_handle_message(
        self,
        user_input: conversation.ConversationInput,
        chat_log: conversation.ChatLog,
    ) -> conversation.ConversationResult:
        options = self.entry.options
        prompts = (user_input.extra_system_prompt, options.get(CONF_SYSTEM_PROMPT))
        extra_prompt = "\n\n".join(p for p in prompts if p) or None
        try:
            await chat_log.async_provide_llm_data(
                user_input.as_llm_context(DOMAIN),
                llm.LLM_API_ASSIST,
                None,
                extra_prompt,
            )
            await self._async_generate(chat_log)
        except conversation.ConverseError as err:
            return err.as_conversation_result()
        except (HomeAssistantError, OpenCodeZenAPIError) as err:
            raise HomeAssistantError(
                "OpenCode Zen could not complete the request"
            ) from err

        return conversation.async_get_result_from_chat_log(user_input, chat_log)

    async def _async_generate(self, chat_log: conversation.ChatLog) -> None:
        api_instance = chat_log.llm_api
        if api_instance is None:
            raise HomeAssistantError("Home Assistant Assist tools are unavailable")

        options = self.entry.options
        model = options.get(CONF_MODEL) or DEFAULT_MODEL
        fallback_model = options.get(CONF_FALLBACK_MODEL) or DEFAULT_MODEL
        auto_fallback = options.get(CONF_AUTO_FALLBACK, DEFAULT_AUTO_FALLBACK)
        tools = _serialize_tools(api_instance)
        headers = {"Authorization": f"Bearer {self.entry.data[CONF_API_KEY]}"}

        for _ in range(MAX_TOOL_ITERATIONS):
            payload: dict[str, Any] = {
                "model": model,
                "messages": _serialize_messages(chat_log.content),
            }
            if tools:
                payload["tools"] = tools
                payload["tool_choice"] = "auto"

            try:
                result = await self._async_chat_completion(payload, headers)
            except OpenCodeZenAPIError as err:
                if (
                    not auto_fallback
                    or model == fallback_model
                    or err.status not in FALLBACK_STATUSES
                ):
                    raise
                result = await self._async_chat_completion(
                    {**payload, "model": fallback_model}, headers
                )
                model = fallback_model
                self.hass.config_entries.async_update_entry(
                    self.entry,
                    options={**self.entry.options, CONF_MODEL: fallback_model},
                )

            try:
                message = result["choices"][0]["message"]
            except (KeyError, IndexError, TypeError) as err:
                raise HomeAssistantError(
                    "OpenCode Zen returned an invalid response"
                ) from err
            if not isinstance(message, dict):
                raise HomeAssistantError("OpenCode Zen returned an invalid response")

            tool_calls = _parse_tool_calls(message.get("tool_calls", []))
            content = message.get("content")
            assistant_content = conversation.AssistantContent(
                agent_id=self.entity_id,
                content=content if isinstance(content, str) else None,
                tool_calls=tool_calls or None,
            )
            async for _ in chat_log.async_add_assistant_content(assistant_content):
                pass
            if not tool_calls:
                return

        raise HomeAssistantError("OpenCode Zen exceeded the tool-call limit")

    async def _async_chat_completion(
        self, payload: dict[str, Any], headers: dict[str, str]
    ) -> dict[str, Any]:
        try:
            async with self.entry.runtime_data.post(
                ZEN_CHAT_COMPLETIONS_URL,
                json=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=120),
                allow_redirects=False,
            ) as response:
                if response.status >= 400:
                    raise OpenCodeZenAPIError(response.status)
                result = await response.json()
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise HomeAssistantError("Could not connect to OpenCode Zen") from err
        if not isinstance(result, dict):
            raise HomeAssistantError("OpenCode Zen returned an invalid response")
        return result


def _serialize_messages(contents: list[Any]) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    for item in contents:
        if isinstance(item, conversation.ToolResultContent):
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": item.tool_call_id,
                    "content": json_dumps(
                        {"data": item.result.data, "error": item.result.error}
                    ),
                }
            )
        elif isinstance(item, conversation.AssistantContent):
            calls = [
                {
                    "id": tool.id,
                    "type": "function",
                    "function": {
                        "name": tool.tool_name,
                        "arguments": json.dumps(tool.tool_args),
                    },
                }
                for tool in item.tool_calls or []
            ]
            message = {"role": "assistant", "content": item.content}
            if calls:
                message["tool_calls"] = calls
            messages.append(message)
        else:
            messages.append({"role": item.role, "content": item.content})
    return messages


def _serialize_tools(api_instance: llm.APIInstance) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": probatio.to_openapi(
                    tool.parameters,
                    custom_serializer=api_instance.custom_serializer,
                    openapi_version="3.1.0",
                ),
            },
        }
        for tool in api_instance.tools
    ]


def _parse_tool_calls(raw_calls: Any) -> list[llm.ToolInput]:
    if not isinstance(raw_calls, list):
        raise HomeAssistantError("OpenCode Zen returned invalid tool calls")

    tool_calls: list[llm.ToolInput] = []
    for raw_call in raw_calls:
        try:
            function = raw_call["function"]
            arguments = json.loads(function.get("arguments") or "{}")
            if not isinstance(arguments, dict):
                raise ValueError("Tool arguments must be a JSON object")
            tool_calls.append(
                llm.ToolInput(
                    id=raw_call["id"],
                    tool_name=function["name"],
                    tool_args=arguments,
                )
            )
        except (KeyError, TypeError, json.JSONDecodeError, ValueError) as err:
            raise HomeAssistantError(
                "OpenCode Zen returned invalid tool arguments"
            ) from err
    return tool_calls
