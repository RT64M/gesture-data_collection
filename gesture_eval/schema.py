from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
import json


class DatasetError(ValueError):
    """Raised when a dataset row is missing required fields or invalid."""


@dataclass(frozen=True)
class DatasetSample:
    sample_id: str
    video_path: Path
    screenshot_path: Path
    ui_categories: list[str]
    person_categories: list[str]
    gesture_possible: bool
    screen_source: str
    screen_generator_version: str | None
    ground_truth_gesture_description: str
    ground_truth_intent: str
    metadata: dict[str, Any]

    @classmethod
    def from_json(cls, row: dict[str, Any], dataset_dir: Path) -> "DatasetSample":
        required = [
            "sample_id",
            "video_path",
            "screenshot_path",
            "ui_categories",
            "person_categories",
            "gesture_possible",
            "screen_source",
            "ground_truth_gesture_description",
            "ground_truth_intent",
        ]
        missing = [field for field in required if field not in row]
        if missing:
            raise DatasetError(f"missing required fields: {', '.join(missing)}")

        sample_id = _require_str(row, "sample_id")
        video_path = _resolve_media_path(dataset_dir, _require_str(row, "video_path"))
        screenshot_path = _resolve_media_path(dataset_dir, _require_str(row, "screenshot_path"))
        ui_categories = _require_str_list(row, "ui_categories")
        person_categories = _require_str_list(row, "person_categories")
        gesture_possible = row["gesture_possible"]
        if not isinstance(gesture_possible, bool):
            raise DatasetError(f"{sample_id}: gesture_possible must be boolean")
        if not gesture_possible:
            raise DatasetError(f"{sample_id}: first version only accepts gesture_possible=true")

        screen_source = _require_str(row, "screen_source")
        screen_generator_version = row.get("screen_generator_version")
        if screen_generator_version is not None and not isinstance(screen_generator_version, str):
            raise DatasetError(f"{sample_id}: screen_generator_version must be string or null")

        gt_gesture = _require_str(row, "ground_truth_gesture_description")
        gt_intent = _require_str(row, "ground_truth_intent")
        metadata = row.get("metadata", {})
        if not isinstance(metadata, dict):
            raise DatasetError(f"{sample_id}: metadata must be an object")

        sample = cls(
            sample_id=sample_id,
            video_path=video_path,
            screenshot_path=screenshot_path,
            ui_categories=ui_categories,
            person_categories=person_categories,
            gesture_possible=gesture_possible,
            screen_source=screen_source,
            screen_generator_version=screen_generator_version,
            ground_truth_gesture_description=gt_gesture,
            ground_truth_intent=gt_intent,
            metadata=metadata,
        )
        sample.validate_media_exists()
        return sample

    def validate_media_exists(self) -> None:
        if not self.video_path.is_file():
            raise DatasetError(f"{self.sample_id}: video_path does not exist: {self.video_path}")
        if not self.screenshot_path.is_file():
            raise DatasetError(f"{self.sample_id}: screenshot_path does not exist: {self.screenshot_path}")

    def to_judge_context(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "ui_categories": self.ui_categories,
            "person_categories": self.person_categories,
            "gesture_possible": self.gesture_possible,
            "screen_source": self.screen_source,
            "screen_generator_version": self.screen_generator_version,
            "metadata": self.metadata,
        }


def load_dataset(path: str | Path) -> list[DatasetSample]:
    dataset_path = Path(path).resolve()
    dataset_dir = dataset_path.parent
    samples: list[DatasetSample] = []
    with dataset_path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                row = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise DatasetError(f"line {line_no}: invalid JSON: {exc}") from exc
            if not isinstance(row, dict):
                raise DatasetError(f"line {line_no}: each row must be a JSON object")
            try:
                samples.append(DatasetSample.from_json(row, dataset_dir))
            except DatasetError as exc:
                raise DatasetError(f"line {line_no}: {exc}") from exc
    if not samples:
        raise DatasetError("dataset is empty")
    return samples


def _resolve_media_path(dataset_dir: Path, value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        path = dataset_dir / path
    return path.resolve()


def _require_str(row: dict[str, Any], field: str) -> str:
    value = row[field]
    if not isinstance(value, str) or not value.strip():
        sample_id = row.get("sample_id", "<unknown>")
        raise DatasetError(f"{sample_id}: {field} must be a non-empty string")
    return value


def _require_str_list(row: dict[str, Any], field: str) -> list[str]:
    value = row[field]
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        sample_id = row.get("sample_id", "<unknown>")
        raise DatasetError(f"{sample_id}: {field} must be a list of non-empty strings")
    return value
