from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol
import json
import os
import time
import uuid

import requests

from gesture_eval.api_keys import api_key_config_error
from gesture_eval.models.base import TimedCallRecord, extract_json_object
from gesture_eval.prompts import PROMPT_VERSION, judge_prompt
from gesture_eval.providers import SHARED_API_KEY_ENV, api_key_env_candidates_for_provider, supports_json_response_format
from gesture_eval.schema import DatasetSample

VALID_SCORES = {"correct", "partial", "wrong"}


@dataclass(frozen=True)
class JudgeResult:
    score: str
    reason: str
    key_difference: str
    call: TimedCallRecord

    def to_json(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "reason": self.reason,
            "key_difference": self.key_difference,
            "call_request_id": self.call.request_id,
        }


class TextJudge(Protocol):
    provider: str
    model: str

    def judge(
        self,
        sample: DatasetSample,
        mode: str,
        predicted_gesture_description: str | None,
        predicted_intent: str | None,
        raw_response: str,
    ) -> JudgeResult:
        """Judge one model prediction against ground truth."""


class OpenAICompatibleJudge:
    def __init__(
        self,
        *,
        provider: str,
        model: str,
        base_url: str,
        api_key: str | None = None,
        api_key_env: str = "JUDGE_API_KEY",
        timeout_seconds: float = 120,
        max_retries: int = 2,
    ):
        self.provider = provider
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.api_key_env = api_key_env
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    def judge(
        self,
        sample: DatasetSample,
        mode: str,
        predicted_gesture_description: str | None,
        predicted_intent: str | None,
        raw_response: str,
    ) -> JudgeResult:
        prompt = judge_prompt(sample, mode, predicted_gesture_description, predicted_intent, raw_response)

        def call_fn() -> str:
            api_key = self.api_key or _api_key_from_env(self.api_key_env, self.provider)
            if not api_key:
                raise RuntimeError(f"missing API key env var: {self.api_key_env}")
            payload = {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
            }
            if supports_json_response_format(self.provider, self.model):
                payload["response_format"] = {"type": "json_object"}
            try:
                response = _post_json_with_retries(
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
                raise RuntimeError(f"{self.provider} judge HTTP {status}: {detail}") from exc
            parsed = json.loads(body)
            return parsed["choices"][0]["message"]["content"]

        return _timed_judge_call(
            provider=self.provider,
            model=self.model,
            sample=sample,
            mode=mode,
            call_fn=call_fn,
            metadata={"prompt": prompt},
        )


class OllamaJudge:
    provider = "ollama"

    def __init__(self, model: str, base_url: str = "http://localhost:11434", timeout_seconds: float = 120, max_retries: int = 2):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    def judge(
        self,
        sample: DatasetSample,
        mode: str,
        predicted_gesture_description: str | None,
        predicted_intent: str | None,
        raw_response: str,
    ) -> JudgeResult:
        prompt = judge_prompt(sample, mode, predicted_gesture_description, predicted_intent, raw_response)

        def call_fn() -> str:
            payload = {
                "model": self.model,
                "stream": False,
                "messages": [{"role": "user", "content": prompt}],
                "format": "json",
            }
            try:
                response = _post_json_with_retries(
                    f"{self.base_url}/api/chat",
                    payload=payload,
                    headers={"Content-Type": "application/json"},
                    timeout_seconds=self.timeout_seconds,
                    max_retries=self.max_retries,
                )
                body = response.text
            except requests.HTTPError as exc:
                detail = exc.response.text if exc.response is not None else str(exc)
                status = exc.response.status_code if exc.response is not None else "?"
                raise RuntimeError(f"Ollama judge HTTP {status}: {detail}") from exc
            parsed = json.loads(body)
            return parsed["message"]["content"]

        return _timed_judge_call(
            provider=self.provider,
            model=self.model,
            sample=sample,
            mode=mode,
            call_fn=call_fn,
            metadata={"prompt": prompt},
        )


class DeepSeekJudge:
    provider = "deepseek"

    def __init__(
        self,
        model: str = "deepseek-v4-pro",
        base_url: str = "https://api.deepseek.com",
        api_key_env: str = "DEEPSEEK_API_KEY",
        timeout_seconds: float = 120,
        max_retries: int = 2,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    def judge(
        self,
        sample: DatasetSample,
        mode: str,
        predicted_gesture_description: str | None,
        predicted_intent: str | None,
        raw_response: str,
    ) -> JudgeResult:
        prompt = judge_prompt(sample, mode, predicted_gesture_description, predicted_intent, raw_response)

        def call_fn() -> str:
            api_key = _api_key_from_env(self.api_key_env, self.provider)
            if not api_key:
                raise RuntimeError(f"missing API key env var: {self.api_key_env}")
            payload = {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
            }
            try:
                response = _post_json_with_retries(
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
                raise RuntimeError(f"DeepSeek HTTP {status}: {detail}") from exc
            parsed = json.loads(body)
            return parsed["choices"][0]["message"]["content"]

        return _timed_judge_call(
            provider=self.provider,
            model=self.model,
            sample=sample,
            mode=mode,
            call_fn=call_fn,
            metadata={"prompt": prompt},
        )


class MockJudge:
    provider = "mock"

    def __init__(self, model: str = "mock-judge"):
        self.model = model

    def judge(
        self,
        sample: DatasetSample,
        mode: str,
        predicted_gesture_description: str | None,
        predicted_intent: str | None,
        raw_response: str,
    ) -> JudgeResult:
        def call_fn() -> str:
            if _normalize_intent(predicted_intent) and _normalize_intent(predicted_intent) == _normalize_intent(sample.ground_truth_intent):
                score = "correct"
                reason = "Predicted intent matches ground truth intent."
                key_difference = ""
            elif predicted_intent:
                score = "partial"
                reason = "Predicted intent contains an interface action but does not exactly match the target intent."
                key_difference = "Intent target or operation may differ from ground truth."
            else:
                score = "wrong"
                reason = "Prediction is missing or empty."
                key_difference = "No intent provided."
            return json.dumps(
                {
                    "score": score,
                    "reason": reason,
                    "key_difference": key_difference,
                },
                ensure_ascii=False,
            )

        prompt = judge_prompt(sample, mode, predicted_gesture_description, predicted_intent, raw_response)
        return _timed_judge_call(
            provider=self.provider,
            model=self.model,
            sample=sample,
            mode=mode,
            call_fn=call_fn,
            metadata={"prompt": prompt},
        )


def _timed_judge_call(
    *,
    provider: str,
    model: str,
    sample: DatasetSample,
    mode: str,
    call_fn: Any,
    metadata: dict[str, Any],
) -> JudgeResult:
    request_id = str(uuid.uuid4())
    started_epoch = time.time()
    raw_response: str | None = None
    parsed: dict[str, Any] | None = None
    error: str | None = None
    score = "wrong"
    reason = "Judge failed before producing a score."
    key_difference = "Judge error."
    try:
        raw_response = call_fn()
        parsed = extract_json_object(raw_response)
        score_value = parsed.get("score")
        if score_value not in VALID_SCORES:
            raise ValueError(f"invalid judge score: {score_value}")
        score = str(score_value)
        reason = str(parsed.get("reason", ""))
        key_difference = str(parsed.get("key_difference", ""))
    except Exception as exc:  # noqa: BLE001 - benchmark must preserve judge failures.
        error = f"{type(exc).__name__}: {exc}"
    ended_epoch = time.time()
    call = TimedCallRecord(
        request_id=request_id,
        role="judge",
        provider=provider,
        model=model,
        prompt_version=PROMPT_VERSION,
        started_at=_iso_now(started_epoch),
        ended_at=_iso_now(ended_epoch),
        latency_ms=round((ended_epoch - started_epoch) * 1000, 3),
        retry_count=0,
        raw_response=raw_response,
        parsed_response=parsed,
        error=error,
        metadata={"sample_id": sample.sample_id, "mode": mode, **metadata},
    )
    return JudgeResult(score=score, reason=reason, key_difference=key_difference, call=call)


def _post_json_with_retries(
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


def _api_key_from_env(api_key_env: str, provider: str) -> str:
    for env_key in api_key_env_candidates_for_provider(provider, preferred_env=api_key_env or SHARED_API_KEY_ENV):
        value = os.environ.get(env_key, "").strip()
        config_error = api_key_config_error(env_key, value)
        if config_error:
            raise RuntimeError(config_error)
        if value:
            return value
    return ""


def _normalize_intent(value: str | None) -> str:
    return " ".join(str(value or "").strip().lower().split())


def _iso_now(epoch_seconds: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch_seconds))
