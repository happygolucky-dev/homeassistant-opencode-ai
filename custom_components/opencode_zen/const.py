DOMAIN = "opencode_zen"
CONF_MODEL, CONF_FALLBACK_MODEL = "model", "fallback_model"
CONF_AUTO_FALLBACK, CONF_SYSTEM_PROMPT = "auto_fallback", "system_prompt"
ZEN_CHAT_COMPLETIONS_URL = "https://opencode.ai/inference/openai/v1/chat/completions"
DEFAULT_MODEL = "gpt-5.4-mini"
DEFAULT_AUTO_FALLBACK = False
MAX_TOOL_ITERATIONS = 8
FALLBACK_STATUSES = frozenset({403, 404, 429})
