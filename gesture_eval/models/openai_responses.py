from __future__ import annotations

from pathlib import Path
from typing import Any
import json
import os
import time

import requests

from gesture_eval.api_keys import api_key_config_error
from gesture_eval.models.base import ModelCallResult, timed_prediction_call
from gesture_eval.models.media import VIDEO_FRAME_SAMPLE_FPS, data_url, video_frame_data_urls
from gesture_eval.providers import SHARED_API_KEY_ENV, api_key_env_candidates_for_provider


class OpenAIResponsesMultimodalClient:
    provider = "gpt"

    def __init__(
        self,
        model: str,
        base_url: str,
        api_key_env: str = "OPENAI_API_KEY",
        api_key: str | None = None,
        provider: str = "gpt",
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
            payload = self._responses_payload(prompt, video_path, screenshot_path)
            try:
                response = _request_json_with_retries(
                    f"{self.base_url}/responses",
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
                raise RuntimeError(f"OpenAI API HTTP {status}: {detail}") from exc
            parsed = json.loads(body)
            return _response_text(parsed)

        return timed_prediction_call(
            provider=self.provider,
            model=self.model,
            prompt_version=prompt_version,
            role=role,
            metadata={
                "prompt": prompt,
                "video_path": str(video_path) if video_path else None,
                "screenshot_path": str(screenshot_path) if screenshot_path else None,
                "video_transport": "sampled_frames" if video_path else None,
                "video_sample_fps": VIDEO_FRAME_SAMPLE_FPS if video_path else None,
                **(metadata or {}),
            },
            call_fn=call_fn,
        )

    def _responses_payload(self, prompt: str, video_path: Path | None, screenshot_path: Path | None) -> dict[str, Any]:
        return {
            "model": self.model,
            "input": [
                {
                    "role": "user",
                    "content": self._content_parts(prompt, video_path, screenshot_path),
                }
            ],
            "text": {"format": {"type": "json_object"}},
        }

    def _content_parts(self, prompt: str, video_path: Path | None, screenshot_path: Path | None) -> list[dict[str, Any]]:
        parts: list[dict[str, Any]] = [{"type": "input_text", "text": prompt}]
        if screenshot_path is not None:
            parts.append({"type": "input_image", "image_url": data_url(screenshot_path)})
        if video_path is not None:
            parts.append({"type": "input_text", "text": "The following images are sampled frames from the gesture video."})
            for frame_url in self._video_frame_urls(video_path):
                parts.append({"type": "input_image", "image_url": frame_url})
        return parts

    def _video_frame_urls(self, video_path: Path) -> list[str]:
        return video_frame_data_urls(video_path, fps=VIDEO_FRAME_SAMPLE_FPS)


def _response_text(payload: dict[str, Any]) -> str:
    text = payload.get("output_text")
    if isinstance(text, str):
        return text
    output = payload.get("output")
    if isinstance(output, list):
        fragments: list[str] = []
        for item in output:
            if not isinstance(item, dict):
                continue
            content = item.get("content")
            if not isinstance(content, list):
                continue
            for part in content:
                if isinstance(part, dict) and isinstance(part.get("text"), str):
                    fragments.append(part["text"])
        if fragments:
            return "\n".join(fragments)
    raise RuntimeError("OpenAI response did not contain output_text")


def _api_key_from_env(api_key_env: str, provider: str) -> str:
    for env_key in api_key_env_candidates_for_provider(provider, preferred_env=api_key_env or SHARED_API_KEY_ENV):
        value = os.environ.get(env_key, "").strip()
        config_error = api_key_config_error(env_key, value)
        if config_error:
            raise RuntimeError(config_error)
        if value:
            return value
    return ""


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
