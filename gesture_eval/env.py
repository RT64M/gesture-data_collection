from __future__ import annotations

from pathlib import Path
import os
import threading

from gesture_eval.api_keys import api_key_config_error, is_valid_api_key_value


_LOCK = threading.Lock()
_LOADED = False
PROVIDER_API_KEY_ENV_KEYS = {
    "openai": "OPENAI_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "google_gemini": "GOOGLE_GEMINI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "qwen": "QWEN_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "shared": "MULTIMODAL_API_KEY",
}

PROVIDER_BASE_URL_ENV_KEYS = {
    "google_gemini": "GOOGLE_GEMINI_BASE_URL",
    "openrouter": "OPENROUTER_BASE_URL",
}

DEFAULT_PROVIDER_BASE_URLS = {
    "google_gemini": "https://api.sharesai.xyz",
    "openrouter": "https://openrouter.ai/api/v1",
}


def project_env_path() -> Path:
    return Path(__file__).resolve().parents[1] / ".env"


def ensure_env_loaded() -> None:
    global _LOADED
    if _LOADED:
        return
    with _LOCK:
        if _LOADED:
            return
        env_path = project_env_path()
        if env_path.is_file():
            for key, value in read_env_file(env_path).items():
                if key not in os.environ:
                    os.environ[key] = value
        _LOADED = True


def read_env_file(env_path: str | Path | None = None) -> dict[str, str]:
    path = Path(env_path) if env_path is not None else project_env_path()
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        parsed = _parse_env_assignment(raw_line)
        if parsed is None:
            continue
        key, value = parsed
        values[key] = _strip_quotes(value.strip())
    return values


def provider_api_settings(env_path: str | Path | None = None) -> dict[str, dict[str, str | bool]]:
    values = read_env_file(env_path)
    settings: dict[str, dict[str, str | bool]] = {}
    for provider, env_key in PROVIDER_API_KEY_ENV_KEYS.items():
        raw_value = values.get(env_key, "").strip()
        config_error = api_key_config_error(env_key, raw_value)
        payload: dict[str, str | bool] = {
            "env_key": env_key,
            "is_configured": is_valid_api_key_value(raw_value),
        }
        if config_error:
            payload["config_error"] = config_error
        base_url_env = PROVIDER_BASE_URL_ENV_KEYS.get(provider, "")
        if base_url_env:
            payload["base_url_env"] = base_url_env
            payload["base_url"] = values.get(base_url_env, "").strip() or DEFAULT_PROVIDER_BASE_URLS.get(provider, "")
        settings[provider] = payload
    return settings


def update_provider_api_keys(
    *,
    openai_api_key: str | None = None,
    gemini_api_key: str | None = None,
    google_gemini_api_key: str | None = None,
    google_gemini_base_url: str | None = None,
    openrouter_api_key: str | None = None,
    openrouter_base_url: str | None = None,
    qwen_api_key: str | None = None,
    deepseek_api_key: str | None = None,
    shared_api_key: str | None = None,
    env_path: str | Path | None = None,
) -> dict[str, dict[str, str | bool]]:
    updates: dict[str, str] = {}
    if openai_api_key is not None and openai_api_key.strip():
        updates["OPENAI_API_KEY"] = openai_api_key.strip()
    if gemini_api_key is not None and gemini_api_key.strip():
        updates["GEMINI_API_KEY"] = gemini_api_key.strip()
    if google_gemini_api_key is not None and google_gemini_api_key.strip():
        updates["GOOGLE_GEMINI_API_KEY"] = google_gemini_api_key.strip()
    if google_gemini_base_url is not None and google_gemini_base_url.strip():
        updates["GOOGLE_GEMINI_BASE_URL"] = google_gemini_base_url.strip().rstrip("/")
    if openrouter_api_key is not None and openrouter_api_key.strip():
        updates["OPENROUTER_API_KEY"] = openrouter_api_key.strip()
    if openrouter_base_url is not None and openrouter_base_url.strip():
        updates["OPENROUTER_BASE_URL"] = openrouter_base_url.strip().rstrip("/")
    if qwen_api_key is not None and qwen_api_key.strip():
        updates["QWEN_API_KEY"] = qwen_api_key.strip()
    if deepseek_api_key is not None and deepseek_api_key.strip():
        updates["DEEPSEEK_API_KEY"] = deepseek_api_key.strip()
    if shared_api_key is not None and shared_api_key.strip():
        updates["MULTIMODAL_API_KEY"] = shared_api_key.strip()
    if updates:
        write_env_values(updates, env_path)
        os.environ.update(updates)
    return provider_api_settings(env_path)


def write_env_values(updates: dict[str, str], env_path: str | Path | None = None) -> None:
    path = Path(env_path) if env_path is not None else project_env_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    remaining = dict(updates)
    output: list[str] = []
    for line in lines:
        parsed = _parse_env_assignment(line)
        if parsed is None:
            output.append(line)
            continue
        key, _ = parsed
        if key not in remaining:
            output.append(line)
            continue
        prefix = "export " if line.lstrip().startswith("export ") else ""
        output.append(f"{prefix}{key}={_format_env_value(remaining.pop(key))}")
    if remaining and output and output[-1].strip():
        output.append("")
    for key, value in remaining.items():
        output.append(f"{key}={_format_env_value(value)}")
    path.write_text("\n".join(output).rstrip() + "\n", encoding="utf-8")


def _parse_env_assignment(raw_line: str) -> tuple[str, str] | None:
    line = raw_line.strip()
    if not line or line.startswith("#"):
        return None
    if line.startswith("export "):
        line = line[7:].strip()
    if "=" not in line:
        return None
    key, value = line.split("=", 1)
    key = key.strip()
    if not key:
        return None
    return key, value


def _format_env_value(value: str) -> str:
    if any(char.isspace() for char in value) or "#" in value or '"' in value or "'" in value:
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return value


def _strip_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value
