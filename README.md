# Home Assistant OpenCode AI

A minimal Home Assistant Assist conversation integration using the OpenCode Console API. It uses HA's Assist LLM API, so model tools are limited to the entities exposed to the selected voice assistant.

## Install

Add this public repository as a custom **Integration** repository in Home Assistant Marketplace, then install it and restart Home Assistant. Alternatively, copy `custom_components/opencode_zen` into your HA `custom_components` directory.

Add **OpenCode AI** under **Settings → Devices & services** with an OpenCode API key beginning `oc_sk_`. Select the OpenCode AI conversation agent for your Assist pipeline.

## Options

Set a primary model ID and optional system instructions in the integration options. Automatic fallback is off by default. When enabled, HTTP 403, 404, or 429 from the primary model retries with the configured fallback model and persists that model as the new primary. The fallback request uses the same API key and can incur charges. OpenCode documents that free-tier models may reject external clients with HTTP 403, so a free model may switch to the fallback immediately.

To keep a compatible voice satellite listening after each response, enable **Keep the satellite listening after every reply** in the integration options. On Kiosk Satellite, also configure **Follow-up delay** under its Assistant settings. The satellite will stop waiting after that delay if you don't speak.

## Data and access

The API key is sent only in the Authorization header. Conversation text, HA Assist instructions, your optional system prompt, and tool results for exposed entities are sent to OpenCode for inference. No HA API token or general HA administrator API is provided to the model. This integration uses Home Assistant's aiohttp session directly and adds no third-party SDK telemetry.
