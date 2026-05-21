from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Any, Callable
import json

from gesture_eval.judge import TextJudge
from gesture_eval.jsonl import JsonlWriter
from gesture_eval.models.base import ModelPrediction, MultimodalModelClient, TimedCallRecord
from gesture_eval.prompts import (
    PROMPT_VERSION,
    gesture_description_prompt,
    intent_from_gesture_prompt,
    single_stage_prompt,
    video_only_prompt,
)
from gesture_eval.schema import DatasetSample
import time

ACTUAL_MODES = ("single", "two_stage", "video_only")
OPENROUTER_ONLY_MODE = "openrouter_only"
RUN_MODES = {"single", "two_stage", "video_only", "both", "all", OPENROUTER_ONLY_MODE}


@dataclass(frozen=True)
class EvaluationResult:
    sample_id: str
    mode: str
    prediction: ModelPrediction | None
    judge: dict[str, Any]
    target_call_request_ids: list[str]
    judge_call_request_id: str

    def to_json(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "mode": self.mode,
            "prediction": None
            if self.prediction is None
            else {
                "gesture_description": self.prediction.gesture_description,
                "predicted_intent": self.prediction.predicted_intent,
                "confidence": self.prediction.confidence,
                "raw_text": self.prediction.raw_text,
                "parsed": self.prediction.parsed,
            },
            "judge": self.judge,
            "target_call_request_ids": self.target_call_request_ids,
            "judge_call_request_id": self.judge_call_request_id,
        }


def run_evaluation(
    *,
    samples: list[DatasetSample],
    model_client: MultimodalModelClient,
    judge: TextJudge,
    output_dir: str | Path,
    mode: str = "both",
    modes: list[str] | None = None,
    run_id: str | None = None,
    config: dict[str, Any] | None = None,
    sample_details: dict[str, dict[str, Any]] | None = None,
    questionnaires: dict[str, dict[str, Any] | None] | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    if modes is None and mode not in RUN_MODES:
        raise ValueError(f"mode must be one of {sorted(RUN_MODES)}")
    started_epoch = time.time()
    started_at = _iso_now(started_epoch)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    active_modes = normalize_modes(mode=mode, modes=modes)
    results: list[EvaluationResult] = []
    calls: list[TimedCallRecord] = []
    total_work = len(samples) * len(active_modes)
    completed_work = 0

    with JsonlWriter(output_path / "call_logs.jsonl") as call_writer, JsonlWriter(output_path / "results.jsonl") as result_writer:
        for sample in samples:
            for active_mode in active_modes:
                result, result_calls = _run_sample(sample, active_mode, model_client, judge)
                results.append(result)
                calls.extend(result_calls)
                for call in result_calls:
                    call_writer.write(call.to_json())
                result_writer.write(result.to_json())
                completed_work += 1
                if progress_callback:
                    progress_callback(
                        {
                            "completed": completed_work,
                            "total": total_work,
                            "current_sample_id": sample.sample_id,
                            "current_mode": active_mode,
                        }
                    )

    ended_epoch = time.time()
    ended_at = _iso_now(ended_epoch)
    total_latency_ms = round((ended_epoch - started_epoch) * 1000, 3)
    summary = summarize_results(results, calls, started_at, ended_at, total_latency_ms)
    (output_path / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    report = build_detailed_report(
        run_id=run_id,
        config=config,
        started_at=started_at,
        ended_at=ended_at,
        total_latency_ms=total_latency_ms,
        samples=samples,
        modes=active_modes,
        results=results,
        calls=calls,
        summary=summary,
        sample_details=sample_details or {},
        questionnaires=questionnaires or {},
    )
    (output_path / "detailed_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_paper_report(report, output_path / "paper_report.md")
    return summary


def expand_modes(mode: str) -> list[str]:
    if mode == "both":
        return ["single", "two_stage"]
    if mode == OPENROUTER_ONLY_MODE:
        return ["single", "two_stage"]
    if mode == "all":
        return list(ACTUAL_MODES)
    if mode in ACTUAL_MODES:
        return [mode]
    raise ValueError(f"unknown mode: {mode}")


def requests_openrouter_only(*, mode: str = "both", modes: list[str] | None = None) -> bool:
    if mode == OPENROUTER_ONLY_MODE:
        return True
    return bool(modes and OPENROUTER_ONLY_MODE in modes)


def normalize_modes(*, mode: str = "both", modes: list[str] | None = None) -> list[str]:
    if modes is None:
        return expand_modes(mode)
    normalized: list[str] = []
    for item in modes:
        for expanded in expand_modes(item):
            if expanded not in normalized:
                normalized.append(expanded)
    if not normalized:
        raise ValueError("at least one evaluation mode is required")
    return normalized


def _run_sample(
    sample: DatasetSample,
    mode: str,
    model_client: MultimodalModelClient,
    judge: TextJudge,
) -> tuple[EvaluationResult, list[TimedCallRecord]]:
    calls: list[TimedCallRecord] = []
    target_call_ids: list[str] = []

    if mode == "single":
        model_result = model_client.infer(
            prompt=single_stage_prompt(sample),
            video_path=sample.video_path,
            screenshot_path=sample.screenshot_path,
            role="single_stage",
            prompt_version=PROMPT_VERSION,
            metadata={"sample_id": sample.sample_id, "mode": mode},
        )
        calls.append(model_result.call)
        target_call_ids.append(model_result.call.request_id)
        prediction = model_result.prediction
        raw_response = model_result.call.raw_response or ""
        predicted_gesture = prediction.gesture_description if prediction else None
        predicted_intent = prediction.predicted_intent if prediction else None
        if model_result.call.error:
            return _failed_result(sample, mode, prediction, target_call_ids, model_result.call.error), calls
    elif mode == "video_only":
        model_result = model_client.infer(
            prompt=video_only_prompt(sample),
            video_path=sample.video_path,
            screenshot_path=None,
            role="video_only_intent",
            prompt_version=PROMPT_VERSION,
            metadata={"sample_id": sample.sample_id, "mode": mode},
        )
        calls.append(model_result.call)
        target_call_ids.append(model_result.call.request_id)
        prediction = model_result.prediction
        raw_response = model_result.call.raw_response or ""
        predicted_gesture = None
        predicted_intent = prediction.predicted_intent if prediction else None
        if model_result.call.error:
            return _failed_result(sample, mode, prediction, target_call_ids, model_result.call.error), calls
    elif mode == "two_stage":
        gesture_result = model_client.infer(
            prompt=gesture_description_prompt(sample),
            video_path=sample.video_path,
            screenshot_path=None,
            role="gesture_description",
            prompt_version=PROMPT_VERSION,
            metadata={"sample_id": sample.sample_id, "mode": mode, "stage": 1},
        )
        calls.append(gesture_result.call)
        target_call_ids.append(gesture_result.call.request_id)
        if gesture_result.call.error:
            return _failed_result(sample, mode, None, target_call_ids, gesture_result.call.error), calls
        gesture_text = ""
        if gesture_result.prediction and gesture_result.prediction.gesture_description:
            gesture_text = gesture_result.prediction.gesture_description

        intent_result = model_client.infer(
            prompt=intent_from_gesture_prompt(sample, gesture_text),
            video_path=None,
            screenshot_path=sample.screenshot_path,
            role="intent_from_gesture",
            prompt_version=PROMPT_VERSION,
            metadata={"sample_id": sample.sample_id, "mode": mode, "stage": 2},
        )
        calls.append(intent_result.call)
        target_call_ids.append(intent_result.call.request_id)
        predicted_intent = intent_result.prediction.predicted_intent if intent_result.prediction else None
        confidence = intent_result.prediction.confidence if intent_result.prediction else None
        raw_response = "\n".join(filter(None, [gesture_result.call.raw_response, intent_result.call.raw_response]))
        prediction = ModelPrediction(
            gesture_description=gesture_text or None,
            predicted_intent=predicted_intent,
            confidence=confidence,
            raw_text=raw_response,
            parsed={
                "gesture_stage": gesture_result.prediction.parsed if gesture_result.prediction else None,
                "intent_stage": intent_result.prediction.parsed if intent_result.prediction else None,
            },
        )
        predicted_gesture = prediction.gesture_description
        if intent_result.call.error:
            return _failed_result(sample, mode, prediction, target_call_ids, intent_result.call.error), calls
    else:
        raise ValueError(f"unknown mode: {mode}")

    judge_result = judge.judge(
        sample=sample,
        mode=mode,
        predicted_gesture_description=predicted_gesture,
        predicted_intent=predicted_intent,
        raw_response=raw_response,
    )
    calls.append(judge_result.call)
    result = EvaluationResult(
        sample_id=sample.sample_id,
        mode=mode,
        prediction=prediction,
        judge=judge_result.to_json(),
        target_call_request_ids=target_call_ids,
        judge_call_request_id=judge_result.call.request_id,
    )
    return result, calls


def _failed_result(
    sample: DatasetSample,
    mode: str,
    prediction: ModelPrediction | None,
    target_call_ids: list[str],
    error: str,
) -> EvaluationResult:
    return EvaluationResult(
        sample_id=sample.sample_id,
        mode=mode,
        prediction=prediction,
        judge={
            "score": "wrong",
            "reason": "Target model failed before producing a valid prediction.",
            "key_difference": error,
            "call_request_id": "",
            "target_error": error,
        },
        target_call_request_ids=target_call_ids,
        judge_call_request_id="",
    )


def summarize_results(
    results: list[EvaluationResult],
    calls: list[TimedCallRecord],
    started_at: str | None = None,
    ended_at: str | None = None,
    total_latency_ms: float | None = None,
) -> dict[str, Any]:
    by_mode: dict[str, dict[str, Any]] = {}
    for result in results:
        mode_summary = by_mode.setdefault(
            result.mode,
            {"total": 0, "correct": 0, "partial": 0, "wrong": 0, "failed_target_calls": 0},
        )
        mode_summary["total"] += 1
        score = result.judge.get("score", "wrong")
        if score in {"correct", "partial", "wrong"}:
            mode_summary[score] += 1
        else:
            mode_summary["wrong"] += 1
    for summary in by_mode.values():
        total = summary["total"] or 1
        summary["accuracy"] = round(summary["correct"] / total, 4)
        summary["partial_rate"] = round(summary["partial"] / total, 4)

    target_latencies = [call.latency_ms for call in calls if call.role != "judge"]
    judge_latencies = [call.latency_ms for call in calls if call.role == "judge"]
    for call in calls:
        call_mode = call.metadata.get("mode")
        if call.role != "judge" and call.error and call_mode in by_mode:
            by_mode[call_mode]["failed_target_calls"] += 1
    failed_result_count = 0
    target_errors = []
    for result in results:
        target_error = result.judge.get("target_error")
        if target_error:
            failed_result_count += 1
            target_errors.append(str(target_error))

    summary = {
        "total_results": len(results),
        "started_at": started_at,
        "ended_at": ended_at,
        "total_latency_ms": total_latency_ms,
        "average_result_latency_ms": round(total_latency_ms / len(results), 3) if total_latency_ms is not None and results else None,
        "by_mode": by_mode,
        "latency_ms": {
            "target_avg": round(mean(target_latencies), 3) if target_latencies else None,
            "target_p95": _percentile(target_latencies, 95),
            "judge_avg": round(mean(judge_latencies), 3) if judge_latencies else None,
            "judge_p95": _percentile(judge_latencies, 95),
        },
        "call_count": len(calls),
    }
    if results and failed_result_count == len(results):
        summary["target_status"] = "failed"
        summary["target_error"] = "; ".join(dict.fromkeys(target_errors))
    return summary


def build_detailed_report(
    *,
    run_id: str | None,
    config: dict[str, Any] | None,
    started_at: str,
    ended_at: str,
    total_latency_ms: float,
    samples: list[DatasetSample],
    modes: list[str],
    results: list[EvaluationResult],
    calls: list[TimedCallRecord],
    summary: dict[str, Any],
    sample_details: dict[str, dict[str, Any]],
    questionnaires: dict[str, dict[str, Any] | None],
) -> dict[str, Any]:
    calls_by_id = {call.request_id: _report_call(call) for call in calls}
    results_by_sample: dict[str, dict[str, Any]] = {}
    for result in results:
        result_json = result.to_json()
        result_json["target_calls"] = [calls_by_id[request_id] for request_id in result.target_call_request_ids if request_id in calls_by_id]
        if result.judge_call_request_id in calls_by_id:
            result_json["judge_call"] = calls_by_id[result.judge_call_request_id]
        results_by_sample.setdefault(result.sample_id, {})[result.mode] = result_json

    sample_entries = []
    for sample in samples:
        detail = sample_details.get(sample.sample_id, {})
        user_id = sample.metadata.get("user_id")
        sample_entries.append(
            {
                "sample_id": sample.sample_id,
                "video_path": str(sample.video_path),
                "screenshot_path": str(sample.screenshot_path),
                "system_os": sample.metadata.get("system_os"),
                "ui_categories": [],
                "person_categories": [],
                "screen_source": sample.screen_source,
                "screen_generator_version": sample.screen_generator_version,
                "ground_truth_gesture_description": sample.ground_truth_gesture_description,
                "ground_truth_intent": sample.ground_truth_intent,
                "metadata": sample.metadata,
                "user": detail.get("user"),
                "screenshot": detail.get("screenshot"),
                "record": detail.get("record"),
                "questionnaire": questionnaires.get(str(user_id)) if user_id else None,
                "results": results_by_sample.get(sample.sample_id, {}),
            }
        )

    return {
        "run_id": run_id,
        "config": config or {},
        "started_at": started_at,
        "ended_at": ended_at,
        "total_latency_ms": total_latency_ms,
        "sample_count": len(samples),
        "modes": modes,
        "summary": summary,
        "calls": [_report_call(call) for call in calls],
        "samples": sample_entries,
    }


def write_paper_report(report: dict[str, Any], output_path: Path) -> None:
    summary = report.get("summary", {})
    by_mode = summary.get("by_mode", {})
    rows = ["| Mode | Total | Correct | Partial | Wrong | Accuracy | Partial Rate |", "|---|---:|---:|---:|---:|---:|---:|"]
    for mode, item in by_mode.items():
        rows.append(
            f"| {mode} | {item.get('total', 0)} | {item.get('correct', 0)} | {item.get('partial', 0)} | "
            f"{item.get('wrong', 0)} | {item.get('accuracy', 0)} | {item.get('partial_rate', 0)} |"
        )
    systems: dict[str, int] = {}
    users = set()
    for sample in report.get("samples", []):
        systems[str(sample.get("system_os") or "unknown")] = systems.get(str(sample.get("system_os") or "unknown"), 0) + 1
        user = sample.get("user") or {}
        if user.get("user_id"):
            users.add(user["user_id"])
    lines = [
        "# Gesture Intention Evaluation Report",
        "",
        "## Abstract",
        f"This report summarizes {report.get('sample_count', 0)} samples evaluated across {', '.join(report.get('modes', []))}.",
        "",
        "## Dataset",
        f"- Samples: {report.get('sample_count', 0)}",
        f"- Participating users: {len(users)}",
        f"- Screenshot systems: {json.dumps(systems, ensure_ascii=False)}",
        "",
        "## Methods",
        "Models were evaluated on gesture-intention tasks using the configured provider and judge. Media is referenced by local path and not embedded.",
        "",
        "## Evaluation Setup",
        f"- Run ID: {report.get('run_id')}",
        f"- Started: {report.get('started_at')}",
        f"- Ended: {report.get('ended_at')}",
        f"- Total latency ms: {report.get('total_latency_ms')}",
        "",
        "## Results",
        *rows,
        "",
        "## Latency Analysis",
        f"- Average result latency ms: {summary.get('average_result_latency_ms')}",
        f"- Target average latency ms: {(summary.get('latency_ms') or {}).get('target_avg')}",
        f"- Judge average latency ms: {(summary.get('latency_ms') or {}).get('judge_avg')}",
        f"- Call count: {summary.get('call_count')}",
        "",
        "## Participant Metadata",
        "Questionnaire snapshots are stored in the run questionnaires directory and summarized in detailed_report.json.",
        "",
        "## Limitations",
        "This report reflects the local dataset records available at evaluation time. It does not embed video, screenshots, or API keys.",
        "",
        "## Appendix",
        "See detailed_report.json for per-sample predictions, judge decisions, prompts, responses, errors, and call timings.",
        "",
    ]
    output_path.write_text("\n".join(lines), encoding="utf-8")


def _report_call(call: TimedCallRecord) -> dict[str, Any]:
    payload = call.to_json()
    metadata = dict(payload.get("metadata") or {})
    payload["input"] = {
        "prompt": metadata.get("prompt"),
        "video_path": metadata.get("video_path"),
        "screenshot_path": metadata.get("screenshot_path"),
        "sample_id": metadata.get("sample_id"),
        "mode": metadata.get("mode"),
        "stage": metadata.get("stage"),
    }
    payload["output"] = {
        "raw_response": payload.get("raw_response"),
        "parsed_response": payload.get("parsed_response"),
        "error": payload.get("error"),
    }
    return payload


def _percentile(values: list[float], percentile: int) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = int(round((percentile / 100) * (len(ordered) - 1)))
    return round(ordered[index], 3)


def _iso_now(epoch_seconds: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch_seconds))
