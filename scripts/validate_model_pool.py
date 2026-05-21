from __future__ import annotations

import argparse
import binascii
import json
from pathlib import Path
import shutil
import sys
import time
from typing import Any
import subprocess
import zlib


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from gesture_eval.env import ensure_env_loaded
from gesture_eval.factory import RunConfig, build_judge, build_model_client
from gesture_eval.providers import DEFAULT_EVALUATION_TARGETS, PROVIDER_MODEL_CANDIDATES, api_key_env_for_model, api_key_env_for_provider
from gesture_eval.schema import DatasetSample, load_dataset


DEFAULT_PROVIDERS = ("gpt", "gemini", "qwen", "deepseek")
DEFAULT_OUTPUT = PROJECT_ROOT / ".tmp-tests" / "model_validation" / "latest.json"
DEFAULT_FIXTURE_DIR = PROJECT_ROOT / ".tmp-tests" / "model_validation" / "fixture"
PROMPT_VERSION = "model_pool_validation_v1"
PROMPT = """Return only a JSON object with these fields:
{"gesture_description":"brief description","predicted_intent":"brief intent","confidence":0.5}

This is a connectivity validation request for a gesture-intention benchmark. Use the provided screenshot and video if available."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Validate hosted candidate models with the existing project .env keys.")
    parser.add_argument("--dataset", default="", help="Optional dataset JSONL used to provide one screenshot/video pair.")
    parser.add_argument("--sample-index", type=int, default=0, help="Dataset sample index to use.")
    parser.add_argument("--fixture-dir", default=str(DEFAULT_FIXTURE_DIR), help="Generated validation media directory.")
    parser.add_argument(
        "--providers",
        default=",".join(DEFAULT_PROVIDERS),
        help="Comma-separated providers to validate. Default: gpt,gemini,qwen,deepseek.",
    )
    parser.add_argument("--targets-only", action="store_true", help="Validate DEFAULT_EVALUATION_TARGETS instead of all candidates.")
    parser.add_argument("--include-model", action="append", default=[], help="Extra provider:model entry. Can be repeated.")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="JSON report path.")
    parser.add_argument("--timeout", type=float, default=60.0, help="Per-request timeout seconds.")
    parser.add_argument("--max-retries", type=int, default=0, help="Per-request retry count.")
    parser.add_argument("--text-only", action="store_true", help="Do not attach screenshot/video media.")
    parser.add_argument("--dry-run", action="store_true", help="Resolve models and keys without calling provider APIs.")
    parser.add_argument("--stop-on-fail", action="store_true", help="Stop after the first failed model call.")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    ensure_env_loaded()
    sample = _load_sample(Path(args.dataset), args.sample_index) if args.dataset else _generated_sample(Path(args.fixture_dir))
    entries = _model_entries(args.providers, args.targets_only, args.include_model)
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    results: list[dict[str, Any]] = []
    started = _utc_now()
    for entry in entries:
        result = _validate_entry(
            entry,
            sample=sample,
            timeout=args.timeout,
            max_retries=args.max_retries,
            text_only=args.text_only,
            dry_run=args.dry_run,
        )
        results.append(result)
        _print_result(result)
        _write_report(output_path, args, started, results)
        if args.stop_on_fail and result["status"] == "failed":
            break

    failed = sum(1 for item in results if item["status"] == "failed")
    skipped = sum(1 for item in results if item["status"] == "skipped")
    passed = sum(1 for item in results if item["status"] == "ok")
    print(f"\nReport: {output_path}")
    print(f"Summary: ok={passed} failed={failed} skipped={skipped}")
    return 1 if failed else 0


def _load_sample(dataset_path: Path, sample_index: int) -> DatasetSample:
    samples = load_dataset(dataset_path)
    if sample_index < 0 or sample_index >= len(samples):
        raise IndexError(f"sample index out of range: {sample_index}")
    return samples[sample_index]


def _generated_sample(fixture_dir: Path) -> DatasetSample:
    fixture_dir.mkdir(parents=True, exist_ok=True)
    screenshot_path = fixture_dir / "validation_screen.png"
    video_path = fixture_dir / "validation_gesture.mp4"
    if not screenshot_path.is_file():
        _write_png(screenshot_path)
    if not video_path.is_file():
        _write_mp4(video_path)
    return DatasetSample(
        sample_id="model_pool_validation_fixture",
        video_path=video_path.resolve(),
        screenshot_path=screenshot_path.resolve(),
        ui_categories=["validation_screen"],
        person_categories=["none"],
        gesture_possible=True,
        screen_source="generated_fixture",
        screen_generator_version=None,
        ground_truth_gesture_description="A short validation gesture is shown.",
        ground_truth_intent="Validate that the model API can process one gesture sample.",
        metadata={"fixture": True},
    )


def _write_png(path: Path, width: int = 160, height: int = 100) -> None:
    def chunk(chunk_type: bytes, payload: bytes) -> bytes:
        checksum = binascii.crc32(chunk_type + payload) & 0xFFFFFFFF
        return len(payload).to_bytes(4, "big") + chunk_type + payload + checksum.to_bytes(4, "big")

    rows = []
    for y in range(height):
        row = bytearray([0])
        for x in range(width):
            if 18 <= x <= 142 and 18 <= y <= 82:
                row.extend((34, 121, 209))
            elif 58 <= x <= 102 and 36 <= y <= 64:
                row.extend((245, 247, 250))
            else:
                shade = 235 + ((x + y) % 12)
                row.extend((shade, shade, shade))
        rows.append(bytes(row))
    raw = b"".join(rows)
    payload = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", width.to_bytes(4, "big") + height.to_bytes(4, "big") + b"\x08\x02\x00\x00\x00")
        + chunk(b"IDAT", zlib.compress(raw, level=9))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(payload)


def _write_mp4(path: Path) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required to generate validation video fixture")
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=160x100:rate=3:duration=1",
        "-pix_fmt",
        "yuv420p",
        str(path),
    ]
    try:
        subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"failed to generate validation video fixture with ffmpeg: {detail}") from exc


def _model_entries(providers: str, targets_only: bool, include_models: list[str]) -> list[dict[str, str]]:
    provider_set = {item.strip() for item in providers.split(",") if item.strip()}
    entries: list[dict[str, str]] = []
    if targets_only:
        entries.extend(item for item in DEFAULT_EVALUATION_TARGETS if item["provider"] in provider_set)
    else:
        for provider in DEFAULT_PROVIDERS:
            if provider not in provider_set:
                continue
            for model in PROVIDER_MODEL_CANDIDATES.get(provider, []):
                entries.append({"provider": provider, "model": model})
    for item in include_models:
        provider, model = _parse_provider_model(item)
        entries.append({"provider": provider, "model": model})
    return _dedupe_entries(entries)


def _parse_provider_model(value: str) -> tuple[str, str]:
    if ":" not in value:
        raise ValueError(f"expected provider:model, got {value!r}")
    provider, model = value.split(":", 1)
    provider = provider.strip()
    model = model.strip()
    if not provider or not model:
        raise ValueError(f"expected provider:model, got {value!r}")
    return provider, model


def _dedupe_entries(entries: list[dict[str, str]]) -> list[dict[str, str]]:
    deduped: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for entry in entries:
        key = (entry["provider"], entry["model"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(entry)
    return deduped


def _validate_entry(
    entry: dict[str, str],
    *,
    sample: Any,
    timeout: float,
    max_retries: int,
    text_only: bool,
    dry_run: bool,
) -> dict[str, Any]:
    provider = entry["provider"]
    model = entry["model"]
    env_key = api_key_env_for_model(provider, model)
    started = time.perf_counter()
    base: dict[str, Any] = {
        "provider": provider,
        "model": model,
        "api_key_env": env_key,
        "started_at": _utc_now(),
    }
    if provider != "ollama" and env_key and not _env_value(env_key):
        return {
            **base,
            "status": "skipped",
            "reason": f"missing {env_key}",
            "latency_ms": 0.0,
        }
    if dry_run:
        return {
            **base,
            "status": "ok",
            "reason": "dry_run",
            "latency_ms": 0.0,
        }
    try:
        if provider == "deepseek":
            call = _validate_judge(provider, model, timeout, max_retries)
        else:
            call = _validate_target(provider, model, sample, timeout, max_retries, text_only)
    except Exception as exc:  # noqa: BLE001 - validation report should capture provider failures.
        return {
            **base,
            "status": "failed",
            "latency_ms": round((time.perf_counter() - started) * 1000, 3),
            "error": _summarize_error(exc),
        }
    latency_ms = round((time.perf_counter() - started) * 1000, 3)
    if call.error:
        return {
            **base,
            "status": "failed",
            "latency_ms": latency_ms,
            "error": _redact(call.error),
            "call_latency_ms": call.latency_ms,
        }
    return {
        **base,
        "status": "ok",
        "latency_ms": latency_ms,
        "call_latency_ms": call.latency_ms,
        "raw_response_preview": _preview(call.raw_response),
        "parsed_response": call.parsed_response,
    }


def _validate_target(provider: str, model: str, sample: Any, timeout: float, max_retries: int, text_only: bool):
    config = RunConfig(
        provider=provider,
        target_model=model,
        request_timeout=timeout,
        max_retries=max_retries,
    )
    client = build_model_client(config)
    result = client.infer(
        prompt=PROMPT,
        video_path=None if text_only else sample.video_path,
        screenshot_path=None if text_only else sample.screenshot_path,
        role="model_pool_validation",
        prompt_version=PROMPT_VERSION,
        metadata={"sample_id": sample.sample_id, "text_only": text_only},
    )
    return result.call


def _validate_judge(provider: str, model: str, timeout: float, max_retries: int):
    sample = DatasetSample(
        sample_id="model_pool_validation_judge",
        video_path=Path("unused.mp4"),
        screenshot_path=Path("unused.png"),
        ui_categories=["validation"],
        person_categories=["none"],
        gesture_possible=True,
        screen_source="generated_fixture",
        screen_generator_version=None,
        ground_truth_gesture_description="A short validation gesture is shown.",
        ground_truth_intent="Select the top-left person card.",
        metadata={"fixture": True},
    )
    config = RunConfig(
        provider="mock",
        target_model="mock-vlm",
        judge_provider=provider,
        judge_model=model,
        request_timeout=timeout,
        max_retries=max_retries,
    )
    judge = build_judge(config)
    result = judge.judge(
        sample=sample,
        mode="single",
        predicted_gesture_description="The user points at the top-left card.",
        predicted_intent="Select the top-left person card.",
        raw_response=json.dumps({"predicted_intent": "Select the top-left person card."}),
    )
    return result.call


def _write_report(output_path: Path, args: argparse.Namespace, started: str, results: list[dict[str, Any]]) -> None:
    payload = {
        "started_at": started,
        "updated_at": _utc_now(),
        "dataset": str(Path(args.dataset)),
        "sample_index": args.sample_index,
        "targets_only": args.targets_only,
        "text_only": args.text_only,
        "dry_run": args.dry_run,
        "results": results,
        "summary": {
            "total": len(results),
            "ok": sum(1 for item in results if item["status"] == "ok"),
            "failed": sum(1 for item in results if item["status"] == "failed"),
            "skipped": sum(1 for item in results if item["status"] == "skipped"),
        },
    }
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _print_result(result: dict[str, Any]) -> None:
    status = result["status"].upper()
    provider = result["provider"]
    model = result["model"]
    latency = result.get("latency_ms", 0.0)
    suffix = ""
    if result["status"] == "skipped":
        suffix = f" - {result.get('reason', '')}"
    elif result["status"] == "failed":
        suffix = f" - {result.get('error', '')}"
    print(f"[{status}] {provider}:{model} ({latency} ms){suffix}")


def _env_value(env_key: str) -> str:
    import os

    return os.environ.get(env_key, "").strip()


def _preview(text: str | None, limit: int = 280) -> str | None:
    if text is None:
        return None
    compact = " ".join(text.split())
    return compact if len(compact) <= limit else compact[: limit - 3] + "..."


def _summarize_error(exc: Exception) -> str:
    return _redact(f"{type(exc).__name__}: {exc}")


def _redact(text: str) -> str:
    import os

    redacted = text
    for key in ("OPENAI_API_KEY", "GEMINI_API_KEY", "QWEN_API_KEY", "DEEPSEEK_API_KEY", "MULTIMODAL_API_KEY"):
        value = os.environ.get(key, "").strip()
        if value:
            redacted = redacted.replace(value, f"<{key}>")
    return redacted


def _utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


if __name__ == "__main__":
    raise SystemExit(main())
