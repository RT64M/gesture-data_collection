from __future__ import annotations

from pathlib import Path
from typing import Any
import base64
import json
import time

import requests

from gesture_eval.models.base import ModelCallResult, timed_prediction_call


class OllamaMultimodalClient:
    provider = "ollama"

    def __init__(self, model: str, base_url: str = "http://localhost:11434", timeout_seconds: float = 120, max_retries: int = 2):
        self.model = model
        self.base_url = base_url.rstrip("/")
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
            images = []
            if screenshot_path is not None:
                images.append(base64.b64encode(screenshot_path.read_bytes()).decode("ascii"))
            video_note = f"\n\nVideo path placeholder for future frame extraction: {video_path}" if video_path else ""
            payload = {
                "model": self.model,
                "stream": False,
                "messages": [
                    {
                        "role": "user",
                        "content": prompt + video_note,
                        "images": images,
                    }
                ],
                "format": "json",
            }
            try:
                response = _request_json_with_retries(
                    f"{self.base_url}/api/chat",
                    payload=payload,
                    timeout_seconds=self.timeout_seconds,
                    max_retries=self.max_retries,
                )
                body = response.text
            except requests.HTTPError as exc:
                detail = exc.response.text if exc.response is not None else str(exc)
                status = exc.response.status_code if exc.response is not None else "?"
                raise RuntimeError(f"Ollama HTTP {status}: {detail}") from exc
            parsed = json.loads(body)
            return parsed["message"]["content"]

        return timed_prediction_call(
            provider=self.provider,
            model=self.model,
            prompt_version=prompt_version,
            role=role,
            metadata={
                "prompt": prompt,
                "video_path": str(video_path) if video_path else None,
                "screenshot_path": str(screenshot_path) if screenshot_path else None,
                **(metadata or {}),
            },
            call_fn=call_fn,
        )


def _request_json_with_retries(url: str, *, payload: dict[str, Any], timeout_seconds: float, max_retries: int) -> requests.Response:
    attempt = 0
    while True:
        try:
            response = requests.post(url, json=payload, headers={"Content-Type": "application/json"}, timeout=timeout_seconds)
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
