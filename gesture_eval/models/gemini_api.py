from __future__ import annotations

from pathlib import Path
from typing import Any
import json
import os
import time

import requests

from gesture_eval.api_keys import api_key_config_error
from gesture_eval.models.base import ModelCallResult, timed_prediction_call
from gesture_eval.models.media import GEMINI_VIDEO_SAMPLE_FPS, VIDEO_FRAME_SAMPLE_FPS, inline_data, video_frame_inline_data
from gesture_eval.providers import SHARED_API_KEY_ENV, api_key_env_candidates_for_provider


class GeminiMultimodalClient:
    provider = "gemini"

    def __init__(
        self,
        model: str,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        api_key_env: str = "GEMINI_API_KEY",
        api_key: str | None = None,
        timeout_seconds: float = 120,
        max_retries: int = 2,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        self.api_key = api_key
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
            payload = self._generate_content_payload(prompt, video_path, screenshot_path)
            model_name = self.model if self.model.startswith("models/") else f"models/{self.model}"
            try:
                response = _request_json_with_retries(
                    f"{self.base_url}/{model_name}:generateContent",
                    params={"key": api_key},
                    payload=payload,
                    headers={"Content-Type": "application/json"},
                    timeout_seconds=self.timeout_seconds,
                    max_retries=self.max_retries,
                )
                body = response.text
            except requests.HTTPError as exc:
                detail = exc.response.text if exc.response is not None else str(exc)
                status = exc.response.status_code if exc.response is not None else "?"
                raise RuntimeError(f"Gemini API HTTP {status}: {detail}") from exc
            parsed = json.loads(body)
            return _candidate_text(parsed)

        call_metadata: dict[str, Any] = {
            "prompt": prompt,
            "video_path": str(video_path) if video_path else None,
            "screenshot_path": str(screenshot_path) if screenshot_path else None,
            **(metadata or {}),
        }
        if video_path:
            is_gemma = _is_gemma_model(self.model)
            call_metadata["video_transport"] = "sampled_frames" if is_gemma else "inline_video"
            if is_gemma:
                call_metadata["video_sample_fps"] = VIDEO_FRAME_SAMPLE_FPS
                call_metadata["video_frame_limit"] = None
            else:
                call_metadata["video_sample_fps"] = GEMINI_VIDEO_SAMPLE_FPS

        return timed_prediction_call(
            provider=self.provider,
            model=self.model,
            prompt_version=prompt_version,
            role=role,
            metadata=call_metadata,
            call_fn=call_fn,
        )

    def _generate_content_payload(self, prompt: str, video_path: Path | None, screenshot_path: Path | None) -> dict[str, Any]:
        parts: list[dict[str, Any]] = [{"text": prompt}]
        if screenshot_path is not None:
            parts.append({"inline_data": inline_data(screenshot_path)})
        if video_path is not None:
            if _is_gemma_model(self.model):
                parts.append({"text": f"The following images are sampled from the gesture video at {VIDEO_FRAME_SAMPLE_FPS:g} frames per second."})
                parts.extend({"inline_data": frame} for frame in self._video_frame_inline_data(video_path))
            else:
                parts.append({"inline_data": inline_data(video_path), "videoMetadata": {"fps": GEMINI_VIDEO_SAMPLE_FPS}})
        return {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "response_mime_type": "application/json",
            },
        }

    def _video_frame_inline_data(self, video_path: Path) -> list[dict[str, str]]:
        return video_frame_inline_data(video_path, max_frames=None, fps=VIDEO_FRAME_SAMPLE_FPS)


def _is_gemma_model(model: str) -> bool:
    return "gemma" in model.lower()


def _candidate_text(payload: dict[str, Any]) -> str:
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise RuntimeError("Gemini response did not contain candidates")
    content = candidates[0].get("content") if isinstance(candidates[0], dict) else None
    parts = content.get("parts") if isinstance(content, dict) else None
    if not isinstance(parts, list):
        raise RuntimeError("Gemini response did not contain content parts")
    fragments = [part["text"] for part in parts if isinstance(part, dict) and isinstance(part.get("text"), str)]
    if not fragments:
        raise RuntimeError("Gemini response did not contain text")
    return "\n".join(fragments)


def _api_key_from_env(api_key_env: str, provider: str) -> str:
    if provider == "gemini" and api_key_env == "GOOGLE_GEMINI_API_KEY":
        candidates = [api_key_env]
    else:
        candidates = api_key_env_candidates_for_provider(provider, preferred_env=api_key_env or SHARED_API_KEY_ENV)
    for env_key in candidates:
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
    params: dict[str, str],
    payload: dict[str, Any],
    headers: dict[str, str],
    timeout_seconds: float,
    max_retries: int,
) -> requests.Response:
    attempt = 0
    while True:
        try:
            response = requests.post(url, params=params, json=payload, headers=headers, timeout=timeout_seconds)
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
