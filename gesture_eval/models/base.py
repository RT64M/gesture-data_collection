from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol
import json
import re
import time
import uuid


@dataclass(frozen=True)
class ModelPrediction:
    gesture_description: str | None
    predicted_intent: str | None
    confidence: float | None
    raw_text: str
    parsed: dict[str, Any] | None = None


@dataclass(frozen=True)
class TimedCallRecord:
    request_id: str
    role: str
    provider: str
    model: str
    prompt_version: str
    started_at: str
    ended_at: str
    latency_ms: float
    retry_count: int
    raw_response: str | None
    parsed_response: dict[str, Any] | None
    error: str | None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "role": self.role,
            "provider": self.provider,
            "model": self.model,
            "prompt_version": self.prompt_version,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "latency_ms": self.latency_ms,
            "retry_count": self.retry_count,
            "raw_response": self.raw_response,
            "parsed_response": self.parsed_response,
            "error": self.error,
            "metadata": self.metadata,
        }


@dataclass(frozen=True)
class ModelCallResult:
    prediction: ModelPrediction | None
    call: TimedCallRecord


class MultimodalModelClient(Protocol):
    provider: str
    model: str

    def infer(
        self,
        prompt: str,
        video_path: Path | None,
        screenshot_path: Path | None,
        role: str,
        prompt_version: str,
        metadata: dict[str, Any] | None = None,
    ) -> ModelCallResult:
        """Run one multimodal inference request and return parsed output plus timing."""


def timed_prediction_call(
    *,
    provider: str,
    model: str,
    prompt_version: str,
    role: str,
    metadata: dict[str, Any] | None,
    call_fn: Any,
) -> ModelCallResult:
    request_id = str(uuid.uuid4())
    started_epoch = time.time()
    started_at = _iso_now(started_epoch)
    raw_response: str | None = None
    parsed: dict[str, Any] | None = None
    error: str | None = None
    prediction: ModelPrediction | None = None
    try:
        raw_response = call_fn()
        parsed = extract_json_object(raw_response)
        prediction = prediction_from_parsed(parsed, raw_response)
    except Exception as exc:  # noqa: BLE001 - errors must be recorded in benchmark logs.
        error = f"{type(exc).__name__}: {exc}"
        if raw_response is not None:
            try:
                parsed = extract_json_object(raw_response)
            except ValueError:
                parsed = None
    ended_epoch = time.time()
    ended_at = _iso_now(ended_epoch)
    call = TimedCallRecord(
        request_id=request_id,
        role=role,
        provider=provider,
        model=model,
        prompt_version=prompt_version,
        started_at=started_at,
        ended_at=ended_at,
        latency_ms=round((ended_epoch - started_epoch) * 1000, 3),
        retry_count=0,
        raw_response=raw_response,
        parsed_response=parsed,
        error=error,
        metadata=metadata or {},
    )
    return ModelCallResult(prediction=prediction, call=call)


def prediction_from_parsed(parsed: dict[str, Any], raw_text: str) -> ModelPrediction:
    confidence_value = parsed.get("confidence")
    confidence: float | None = None
    if isinstance(confidence_value, (int, float)):
        confidence = float(confidence_value)
    gesture_description = parsed.get("gesture_description")
    predicted_intent = parsed.get("predicted_intent")
    if gesture_description is not None and not isinstance(gesture_description, str):
        gesture_description = str(gesture_description)
    if predicted_intent is not None and not isinstance(predicted_intent, str):
        predicted_intent = str(predicted_intent)
    return ModelPrediction(
        gesture_description=gesture_description,
        predicted_intent=predicted_intent,
        confidence=confidence,
        raw_text=raw_text,
        parsed=parsed,
    )


def extract_json_object(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
        stripped = re.sub(r"\s*```$", "", stripped)
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("response does not contain a JSON object")
        parsed = json.loads(stripped[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("response JSON must be an object")
    return parsed


def _iso_now(epoch_seconds: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch_seconds))
