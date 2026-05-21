from __future__ import annotations


def is_valid_api_key_value(value: str) -> bool:
    stripped = value.strip()
    if not stripped:
        return False
    return not _looks_like_url(stripped)


def api_key_config_error(env_key: str, value: str) -> str:
    if _looks_like_url(value.strip()):
        return f"{env_key} looks like a URL, not an API key"
    return ""


def _looks_like_url(value: str) -> bool:
    return value.lower().startswith(("http://", "https://"))
