from __future__ import annotations

from dataclasses import dataclass

from gesture_eval.env import ensure_env_loaded
from gesture_eval.judge import DeepSeekJudge, MockJudge, OllamaJudge, OpenAICompatibleJudge
from gesture_eval.models.gemini_api import GeminiMultimodalClient
from gesture_eval.models.mock import MockMultimodalClient
from gesture_eval.models.ollama import OllamaMultimodalClient
from gesture_eval.models.openai_api import OpenAICompatibleMultimodalClient
from gesture_eval.models.openai_responses import OpenAIResponsesMultimodalClient
from gesture_eval.providers import HOSTED_PROVIDERS, MOCK_PROVIDER, api_key_env_for_model, api_key_env_for_provider, base_url_for, base_url_for_model, is_hosted_provider


@dataclass(frozen=True)
class RunConfig:
    provider: str
    target_model: str
    judge_provider: str = "deepseek"
    judge_model: str = "deepseek-v4-pro"
    api_base_url: str = "https://api.openai.com/v1"
    api_key_env: str = "MULTIMODAL_API_KEY"
    ollama_base_url: str = "http://localhost:11434"
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_api_key_env: str = "DEEPSEEK_API_KEY"
    judge_api_key_env: str = "JUDGE_API_KEY"
    request_timeout: float = 120
    max_retries: int = 2


def build_model_client(config: RunConfig):
    ensure_env_loaded()
    if config.provider == MOCK_PROVIDER:
        return MockMultimodalClient(model=config.target_model)
    if config.provider == "api":
        return OpenAICompatibleMultimodalClient(
            model=config.target_model,
            base_url=config.api_base_url,
            api_key_env=api_key_env_for_provider("api"),
            timeout_seconds=config.request_timeout,
            max_retries=config.max_retries,
        )
    if config.provider == "gpt":
        return OpenAIResponsesMultimodalClient(
            model=config.target_model,
            base_url=base_url_for(config.provider),
            api_key_env=api_key_env_for_provider(config.provider),
            provider=config.provider,
            timeout_seconds=config.request_timeout,
            max_retries=config.max_retries,
        )
    if config.provider == "gemini":
        return GeminiMultimodalClient(
            model=config.target_model,
            base_url=base_url_for_model(config.provider, config.target_model),
            api_key_env=api_key_env_for_model(config.provider, config.target_model),
            timeout_seconds=config.request_timeout,
            max_retries=config.max_retries,
        )
    if is_hosted_provider(config.provider):
        return OpenAICompatibleMultimodalClient(
            model=config.target_model,
            base_url=base_url_for_model(config.provider, config.target_model),
            api_key_env=api_key_env_for_provider(config.provider),
            provider=config.provider,
            timeout_seconds=config.request_timeout,
            max_retries=config.max_retries,
        )
    if config.provider == "ollama":
        return OllamaMultimodalClient(
            model=config.target_model,
            base_url=config.ollama_base_url,
            timeout_seconds=config.request_timeout,
            max_retries=config.max_retries,
        )
    raise ValueError(f"unsupported provider: {config.provider}")


def build_judge(config: RunConfig):
    ensure_env_loaded()
    if config.judge_provider == MOCK_PROVIDER:
        return MockJudge(model=config.judge_model)
    if config.judge_provider == "ollama":
        return OllamaJudge(
            model=config.judge_model,
            base_url=config.ollama_base_url,
            timeout_seconds=config.request_timeout,
            max_retries=config.max_retries,
        )
    if config.judge_provider in HOSTED_PROVIDERS and config.judge_provider != "deepseek":
        return OpenAICompatibleJudge(
            provider=config.judge_provider,
            model=config.judge_model,
            base_url=base_url_for(config.judge_provider),
            api_key_env=api_key_env_for_provider(config.judge_provider),
            timeout_seconds=config.request_timeout,
            max_retries=config.max_retries,
        )
    if config.judge_provider == "deepseek":
        return DeepSeekJudge(
            model=config.judge_model,
            base_url=config.deepseek_base_url,
            api_key_env=api_key_env_for_provider("deepseek"),
            timeout_seconds=config.request_timeout,
            max_retries=config.max_retries,
        )
    raise ValueError(f"unsupported judge provider: {config.judge_provider}")
