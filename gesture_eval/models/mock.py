from __future__ import annotations

from pathlib import Path
from typing import Any
import json

from gesture_eval.models.base import ModelCallResult, timed_prediction_call


class MockMultimodalClient:
    provider = "mock"

    def __init__(self, model: str = "mock-vlm"):
        self.model = model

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
            if role == "gesture_description":
                payload = {
                    "gesture_description": "The user points toward the highlighted person card.",
                    "confidence": 0.82,
                }
            elif role == "intent_from_gesture":
                payload = {
                    "predicted_intent": "Select the person card indicated by the gesture.",
                    "confidence": 0.78,
                }
            elif role == "video_only_intent":
                payload = {
                    "predicted_intent": "Perform the computer operation indicated by the gesture.",
                    "confidence": 0.62,
                }
            else:
                payload = {
                    "gesture_description": "The user points toward the highlighted person card.",
                    "predicted_intent": "Select the person card indicated by the gesture.",
                    "confidence": 0.8,
                }
            return json.dumps(payload, ensure_ascii=False)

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
