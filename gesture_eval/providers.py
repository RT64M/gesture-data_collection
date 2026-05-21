from __future__ import annotations

from typing import Any
import json
import os
import time
from urllib.parse import urlsplit

import requests

from gesture_eval.env import ensure_env_loaded


MOCK_PROVIDER = "mock"

LOCAL_PROVIDER = "ollama"
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
GOOGLE_GEMINI_API_KEY_ENV = "GOOGLE_GEMINI_API_KEY"
GOOGLE_GEMINI_BASE_URL_ENV = "GOOGLE_GEMINI_BASE_URL"
DEFAULT_GOOGLE_GEMINI_BASE_URL = "https://api.sharesai.xyz"
OPENROUTER_API_KEY_ENV = "OPENROUTER_API_KEY"
OPENROUTER_BASE_URL_ENV = "OPENROUTER_BASE_URL"
DEFAULT_OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

HOSTED_PROVIDERS: dict[str, dict[str, str]] = {
    "gpt": {
        "label": "GPT",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-5.5-pro",
    },
    "gemini": {
        "label": "Gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "default_model": "gemini-3-flash-preview",
    },
    "qwen": {
        "label": "Qwen",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "default_model": "qwen3.5-flash",
    },
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com",
        "default_model": "deepseek-v4-pro",
    },
    "openrouter": {
        "label": "OpenRouter",
        "base_url": DEFAULT_OPENROUTER_BASE_URL,
        "default_model": "openai/gpt-5.1",
    },
}

PROVIDER_MODEL_CANDIDATES: dict[str, list[str]] = {
    "gpt": ["gpt-5.5-pro", "gpt-5.5", "gpt-5.4", "gpt-4.1"],
    "gemini": [
        "gemini-3.1-pro-preview",
        "gemini-3-flash-preview",
        "gemma-4-26b-a4b-it",
        "gemini-3-pro-preview",
    ],
    "qwen": ["qwen3.5-flash", "qwen3.5-plus", "qwen3-vl-8b-instruct", "qwen3-vl-plus", "qwen3-vl-flash"],
    "deepseek": ["deepseek-v4-pro", "deepseek-chat"],
    "openrouter": [
        "qwen/qwen3.5-flash-02-23",
        "qwen/qwen3.5-plus-20260420",
        "qwen/qwen3-vl-8b-instruct",
        "google/gemma-4-26b-a4b-it",
        "google/gemini-3.1-pro-preview",
        "google/gemini-3-flash-preview",
        "deepseek/deepseek-v4-pro",
        "openai/gpt-5.1",
        "openai/gpt-4.1",
        "google/gemini-2.5-pro",
        "qwen/qwen3-vl-235b-a22b",
    ],
    MOCK_PROVIDER: ["mock-vlm", "mock-judge"],
}

OPENROUTER_MODEL_ALIASES: dict[tuple[str, str], str] = {
    ("qwen", "qwen3.5-flash"): "qwen/qwen3.5-flash-02-23",
    ("qwen", "qwen3.5-plus"): "qwen/qwen3.5-plus-20260420",
    ("qwen", "qwen3-vl-8b-instruct"): "qwen/qwen3-vl-8b-instruct",
    ("gemini", "gemma-4-26b-a4b-it"): "google/gemma-4-26b-a4b-it",
    ("gemini", "gemini-3.1-pro-preview"): "google/gemini-3.1-pro-preview",
    ("gemini", "gemini-3-flash-preview"): "google/gemini-3-flash-preview",
    ("deepseek", "deepseek-v4-pro"): "deepseek/deepseek-v4-pro",
}

DEFAULT_EVALUATION_TARGETS: list[dict[str, str]] = [
    {"provider": "qwen", "model": "qwen3.5-flash"},
    {"provider": "qwen", "model": "qwen3.5-plus"},
    {"provider": "qwen", "model": "qwen3-vl-8b-instruct"},
    {"provider": "gemini", "model": "gemma-4-26b-a4b-it"},
    {"provider": "gemini", "model": "gemini-3.1-pro-preview"},
    {"provider": "gemini", "model": "gemini-3-flash-preview"},
]

DEFAULT_EVALUATION_JUDGE: dict[str, str] = {"provider": "deepseek", "model": "deepseek-v4-pro"}

PROVIDER_API_KEY_ENVS: dict[str, str] = {
    "api": "OPENAI_API_KEY",
    "gpt": "OPENAI_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "qwen": "QWEN_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "openrouter": OPENROUTER_API_KEY_ENV,
}

SHARED_API_KEY_ENV = "MULTIMODAL_API_KEY"


def provider_choices(include_mock: bool = False) -> list[tuple[str, str]]:
    choices = [(key, value["label"]) for key, value in HOSTED_PROVIDERS.items()]
    choices.append((LOCAL_PROVIDER, "Ollama"))
    if include_mock:
        choices.append((MOCK_PROVIDER, "Mock"))
    return choices


def default_model(provider: str) -> str:
    if provider == LOCAL_PROVIDER:
        return ""
    return HOSTED_PROVIDERS[provider]["default_model"]


def openrouter_model_for(provider: str, model: str) -> str:
    normalized_provider = provider.strip().lower()
    normalized_model = model.strip()
    if normalized_provider == "openrouter" or "/" in normalized_model:
        return normalized_model
    return OPENROUTER_MODEL_ALIASES.get((normalized_provider, normalized_model), normalized_model)


def base_url_for(provider: str) -> str:
    if provider == LOCAL_PROVIDER:
        return DEFAULT_OLLAMA_BASE_URL
    if provider == "openrouter":
        return os.environ.get(OPENROUTER_BASE_URL_ENV, DEFAULT_OPENROUTER_BASE_URL).strip().rstrip("/") or DEFAULT_OPENROUTER_BASE_URL
    return HOSTED_PROVIDERS[provider]["base_url"]


def base_url_for_model(provider: str, model: str) -> str:
    if provider == "gemini" and is_gemini_pro_model(model):
        return _normalize_google_gemini_base_url(os.environ.get(GOOGLE_GEMINI_BASE_URL_ENV, DEFAULT_GOOGLE_GEMINI_BASE_URL))
    return base_url_for(provider)


def is_gemini_pro_model(model: str) -> bool:
    normalized = model.lower()
    return "gemini" in normalized and "pro" in normalized and "gemma" not in normalized


def api_key_env_for_model(provider: str, model: str) -> str:
    if provider == "gemini" and is_gemini_pro_model(model):
        return GOOGLE_GEMINI_API_KEY_ENV
    return api_key_env_for_provider(provider)


def allows_shared_api_key_fallback(provider: str, model: str) -> bool:
    return not (provider == "gemini" and is_gemini_pro_model(model))


def is_hosted_provider(provider: str) -> bool:
    return provider in HOSTED_PROVIDERS


def supports_json_response_format(provider: str, model: str) -> bool:
    normalized_model = model.lower()
    if provider == "gemini" and "gemma" in normalized_model:
        return False
    return True


def list_provider_models(
    *,
    provider: str,
    api_key: str | None = None,
    ollama_base_url: str = DEFAULT_OLLAMA_BASE_URL,
    timeout_seconds: float = 20,
) -> list[str]:
    ensure_env_loaded()
    if provider == MOCK_PROVIDER:
        return PROVIDER_MODEL_CANDIDATES[MOCK_PROVIDER]
    if provider == LOCAL_PROVIDER:
        return list_ollama_models(ollama_base_url, timeout_seconds=timeout_seconds)
    if provider in HOSTED_PROVIDERS:
        resolved_api_key = api_key if api_key is not None else os.environ.get(api_key_env_for_provider(provider), "")
        if not resolved_api_key.strip():
            return PROVIDER_MODEL_CANDIDATES.get(provider, [])
        try:
            models = list_openai_compatible_models(
                HOSTED_PROVIDERS[provider]["base_url"],
                resolved_api_key,
                timeout_seconds=timeout_seconds,
            )
        except RuntimeError:
            return PROVIDER_MODEL_CANDIDATES.get(provider, [])
        return _merge_model_candidates(provider, models)
    raise ValueError(f"unsupported provider: {provider}")


def list_openai_compatible_models(base_url: str, api_key: str, timeout_seconds: float = 20) -> list[str]:
    if not api_key.strip():
        raise ValueError("api_key is required")
    try:
        response = _request_with_retries(
            "GET",
            f"{base_url.rstrip('/')}/models",
            headers={"Authorization": f"Bearer {api_key.strip()}"},
            timeout_seconds=timeout_seconds,
        )
        payload = response.json()
    except requests.HTTPError as exc:
        detail = exc.response.text if exc.response is not None else str(exc)
        status = exc.response.status_code if exc.response is not None else "?"
        raise RuntimeError(f"Models HTTP {status}: {detail}") from exc
    data = payload.get("data", [])
    if not isinstance(data, list):
        return []
    models = []
    for item in data:
        if isinstance(item, dict) and item.get("id"):
            models.append(str(item["id"]))
    return sorted(set(models))


def list_ollama_models(base_url: str, timeout_seconds: float = 20) -> list[str]:
    try:
        response = _request_with_retries(
            "GET",
            f"{base_url.rstrip('/')}/api/tags",
            timeout_seconds=timeout_seconds,
        )
        payload = response.json()
    except requests.HTTPError as exc:
        detail = exc.response.text if exc.response is not None else str(exc)
        status = exc.response.status_code if exc.response is not None else "?"
        raise RuntimeError(f"Ollama models HTTP {status}: {detail}") from exc
    models = payload.get("models", [])
    if not isinstance(models, list):
        return []
    names = []
    for item in models:
        if isinstance(item, dict):
            name = item.get("name") or item.get("model")
            if name:
                names.append(str(name))
    return sorted(set(names))


def provider_config_for_browser() -> dict[str, Any]:
    provider_display = {
        provider: {
            "label": values["label"],
            "base_url": base_url_for(provider),
            "api_key_env": api_key_env_for_provider(provider),
            "base_url_env": OPENROUTER_BASE_URL_ENV if provider == "openrouter" else "",
        }
        for provider, values in HOSTED_PROVIDERS.items()
    }
    provider_display["google_gemini"] = {
        "label": "Gemini Pro third-party",
        "base_url": _normalize_google_gemini_base_url(os.environ.get(GOOGLE_GEMINI_BASE_URL_ENV, DEFAULT_GOOGLE_GEMINI_BASE_URL)),
        "api_key_env": GOOGLE_GEMINI_API_KEY_ENV,
        "base_url_env": GOOGLE_GEMINI_BASE_URL_ENV,
    }
    provider_display[LOCAL_PROVIDER] = {
        "label": "Ollama",
        "base_url": DEFAULT_OLLAMA_BASE_URL,
        "api_key_env": "",
        "base_url_env": "",
    }
    provider_display[MOCK_PROVIDER] = {
        "label": "Mock",
        "base_url": "",
        "api_key_env": "",
        "base_url_env": "",
    }
    return {
        "hosted": {
            provider: {
                **values,
                "base_url": base_url_for(provider),
                "api_key_env": api_key_env_for_provider(provider),
                "base_url_env": OPENROUTER_BASE_URL_ENV if provider == "openrouter" else "",
            }
            for provider, values in HOSTED_PROVIDERS.items()
        },
        "modelCandidates": PROVIDER_MODEL_CANDIDATES,
        "defaultEvaluationTargets": DEFAULT_EVALUATION_TARGETS,
        "defaultEvaluationJudge": DEFAULT_EVALUATION_JUDGE,
        "ollamaBaseUrl": DEFAULT_OLLAMA_BASE_URL,
        "providerDisplay": provider_display,
        "defaults": {
            **{provider: default_model(provider) for provider in HOSTED_PROVIDERS},
            LOCAL_PROVIDER: "",
            MOCK_PROVIDER: "mock-vlm",
        },
    }


def api_key_env_for_provider(provider: str) -> str:
    return PROVIDER_API_KEY_ENVS.get(provider, "")


def api_key_env_candidates_for_provider(provider: str, preferred_env: str = SHARED_API_KEY_ENV) -> list[str]:
    candidates = [preferred_env, SHARED_API_KEY_ENV, api_key_env_for_provider(provider)]
    return [item for index, item in enumerate(candidates) if item and item not in candidates[:index]]


def _merge_model_candidates(provider: str, models: list[str]) -> list[str]:
    preferred = PROVIDER_MODEL_CANDIDATES.get(provider, [])
    merged = [*preferred, *models]
    return [item for index, item in enumerate(merged) if item and item not in merged[:index]]


def _normalize_google_gemini_base_url(base_url: str) -> str:
    stripped = base_url.strip().rstrip("/")
    if not stripped:
        stripped = DEFAULT_GOOGLE_GEMINI_BASE_URL
    path = urlsplit(stripped).path.rstrip("/")
    if not path:
        return f"{stripped}/v1beta"
    return stripped


def _request_with_retries(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout_seconds: float = 20,
    max_retries: int = 2,
) -> requests.Response:
    attempt = 0
    while True:
        try:
            response = requests.request(method, url, headers=headers, timeout=timeout_seconds)
            if response.status_code >= 500 and attempt < max_retries:
                time.sleep(2**attempt)
                attempt += 1
                continue
            response.raise_for_status()
            return response
        except (requests.Timeout, requests.ConnectionError) as exc:
            if attempt >= max_retries:
                raise RuntimeError(f"{type(exc).__name__}: {exc}") from exc
            time.sleep(2**attempt)
            attempt += 1
