from __future__ import annotations

from pathlib import Path
from typing import Any
import json
import os
import time

import requests

from gesture_eval.api_keys import api_key_config_error
from gesture_eval.models.base import ModelCallResult, timed_prediction_call
from gesture_eval.models.media import QWEN_VIDEO_SAMPLE_FPS, VIDEO_FRAME_SAMPLE_FPS, data_url, qwen_video_data_url, video_frame_data_urls
from gesture_eval.providers import SHARED_API_KEY_ENV, api_key_env_candidates_for_provider, supports_json_response_format


class OpenAICompatibleMultimodalClient:
    provider = "api"

    def __init__(
        self,
        model: str,
        base_url: str,
        api_key_env: str = "MULTIMODAL_API_KEY",
        api_key: str | None = None,
        provider: str = "api",
        timeout_seconds: float = 120,
        max_retries: int = 2,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        self.api_key = api_key
        self.provider = provider
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    def infer(
        self,
        prompt: str,
        video_path: Path | None,
        screenshot_path: Path | None,
        role: str,
        prompt_version: str,
        metadata: dict[str, Any] | None = None,
    ) -> ModelCallResult:
        def call_fn() -> str:
            api_key = self.api_key or _api_key_from_env(self.api_key_env, self.provider)
            if not api_key:
                raise RuntimeError(f"missing API key env var: {self.api_key_env}")
            payload = self._chat_payload(prompt, video_path, screenshot_path)
            try:
                response = _request_json_with_retries(
                    f"{self.base_url}/chat/completions",
                    payload=payload,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    timeout_seconds=self.timeout_seconds,
                    max_retries=self.max_retries,
                )
                body = response.text
            except requests.HTTPError as exc:
                detail = exc.response.text if exc.response is not None else str(exc)
                status = exc.response.status_code if exc.response is not None else "?"
                context = _authentication_error_context(self.provider, status, detail)
                if context:
                    raise RuntimeError(f"{context}: API HTTP {status}: {detail}") from exc
                raise RuntimeError(f"API HTTP {status}: {detail}") from exc
            parsed = json.loads(body)
            return parsed["choices"][0]["message"]["content"]

        return timed_prediction_call(
            provider=self.provider,
            model=self.model,
            prompt_version=prompt_version,
            role=role,
            metadata={
                "prompt": prompt,
                "video_path": str(video_path) if video_path else None,
                "screenshot_path": str(screenshot_path) if screenshot_path else None,
                "video_transport": "mp4_data_url" if video_path and self.provider == "qwen" else None,
                "video_sample_fps": QWEN_VIDEO_SAMPLE_FPS if video_path and self.provider == "qwen" else (
                    VIDEO_FRAME_SAMPLE_FPS if video_path and self.provider not in {"qwen", "gemini"} else None
                ),
                **(metadata or {}),
            },
            call_fn=call_fn,
        )

    def _content_parts(self, prompt: str, video_path: Path | None, screenshot_path: Path | None) -> list[dict[str, Any]]:
        parts: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        if screenshot_path is not None:
            parts.append({"type": "image_url", "image_url": {"url": data_url(screenshot_path)}})
        if video_path is not None:
            if self.provider == "qwen":
                parts.append({"type": "video_url", "video_url": {"url": qwen_video_data_url(video_path), "fps": QWEN_VIDEO_SAMPLE_FPS}})
            elif self.provider == "gemini":
                parts.append({"type": "image_url", "image_url": {"url": data_url(video_path)}})
            else:
                parts.append({"type": "text", "text": "The following images are sampled frames from the gesture video."})
                for frame_url in video_frame_data_urls(video_path, fps=VIDEO_FRAME_SAMPLE_FPS):
                    parts.append({"type": "image_url", "image_url": {"url": frame_url}})
        return parts

    def _chat_payload(self, prompt: str, video_path: Path | None, screenshot_path: Path | None) -> dict[str, Any]:
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": self._content_parts(prompt, video_path, screenshot_path),
                }
            ],
        }
        if supports_json_response_format(self.provider, self.model):
            payload["response_format"] = {"type": "json_object"}
        if self.provider == "qwen":
            payload["enable_thinking"] = False
        return payload


def _api_key_from_env(api_key_env: str, provider: str) -> str:
    for env_key in api_key_env_candidates_for_provider(provider, preferred_env=api_key_env or SHARED_API_KEY_ENV):
        value = os.environ.get(env_key, "").strip()
        config_error = api_key_config_error(env_key, value)
        if config_error:
            raise RuntimeError(config_error)
        if value:
            return value
    return ""


def _authentication_error_context(provider: str, status: int | str, detail: str) -> str:
    if provider != "openrouter" or str(status) != "401":
        return ""
    if "missing authentication header" not in detail.lower():
        return ""
    return "OpenRouter rejected the request as unauthenticated; check OPENROUTER_API_KEY is saved as a real sk-or-v1 key"


def _request_json_with_retries(
    url: str,
    *,
    payload: dict[str, Any],
    headers: dict[str, str],
    timeout_seconds: float,
    max_retries: int,
) -> requests.Response:
    attempt = 0
    while True:
        try:
            response = requests.post(url, json=payload, headers=headers, timeout=timeout_seconds)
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
