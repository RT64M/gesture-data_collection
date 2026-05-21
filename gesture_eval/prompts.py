from __future__ import annotations

from pathlib import Path
from string import Template
from typing import Any
import json

from gesture_eval.schema import DatasetSample

PROMPT_VERSION = "v1"
PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"


def single_stage_prompt(sample: DatasetSample) -> str:
    return _render(
        "single_stage.md",
        _sample_context(sample),
    )


def video_only_prompt(sample: DatasetSample) -> str:
    return _render(
        "video_only.md",
        _sample_context(sample),
    )


def gesture_description_prompt(sample: DatasetSample) -> str:
    return _render(
        "gesture_description.md",
        _sample_context(sample),
    )


def intent_from_gesture_prompt(sample: DatasetSample, gesture_description: str) -> str:
    return _render(
        "intent_from_gesture.md",
        {
            **_sample_context(sample),
            "gesture_description": gesture_description,
        },
    )


def judge_prompt(
    sample: DatasetSample,
    mode: str,
    predicted_gesture_description: str | None,
    predicted_intent: str | None,
    raw_response: str,
) -> str:
    return _render(
        "judge.md",
        {
            "sample_context": json.dumps(sample.to_judge_context(), ensure_ascii=False, indent=2),
            "mode": mode,
            "ground_truth_gesture_description": sample.ground_truth_gesture_description,
            "ground_truth_intent": sample.ground_truth_intent,
            "predicted_gesture_description": predicted_gesture_description or "",
            "predicted_intent": predicted_intent or "",
            "raw_response": raw_response,
        },
    )


def _sample_context(sample: DatasetSample) -> dict[str, str]:
    return {
        "sample_id": sample.sample_id,
        "system_os": sample.metadata.get("system_os", ""),
    }


def _render(filename: str, values: dict[str, Any]) -> str:
    template = Template((PROMPT_DIR / filename).read_text(encoding="utf-8"))
    return template.safe_substitute({key: str(value) for key, value in values.items()})
