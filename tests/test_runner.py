import json
from pathlib import Path
import shutil
import unittest
import uuid

from gesture_eval.judge import MockJudge
from gesture_eval.models.base import ModelCallResult, timed_prediction_call
from gesture_eval.models.mock import MockMultimodalClient
from gesture_eval.runner import expand_modes, run_evaluation
from gesture_eval.schema import load_dataset


class RunnerTests(unittest.TestCase):
    def test_runner_both_modes_writes_logs(self) -> None:
        samples = load_dataset(Path("examples/dataset.jsonl"))
        tmp_path = Path(".tmp-tests") / f"runner-{uuid.uuid4().hex}"
        try:
            tmp_path.mkdir(parents=True, exist_ok=False)

            summary = run_evaluation(
                samples=samples,
                model_client=MockMultimodalClient(),
                judge=MockJudge(),
                mode="both",
                output_dir=tmp_path,
            )

            self.assertEqual(summary["total_results"], 6)
            self.assertEqual(set(summary["by_mode"]), {"single", "two_stage"})
            self.assertEqual(summary["call_count"], 15)

            result_lines = (tmp_path / "results.jsonl").read_text(encoding="utf-8").strip().splitlines()
            call_lines = (tmp_path / "call_logs.jsonl").read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(result_lines), 6)
            self.assertEqual(len(call_lines), 15)

            calls = [json.loads(line) for line in call_lines]
            self.assertTrue(all(isinstance(call.get("latency_ms"), (int, float)) for call in calls))
            self.assertTrue(all(call.get("started_at") and call.get("ended_at") for call in calls))
            self.assertTrue(any(call["role"] == "single_stage" for call in calls))
            self.assertTrue(any(call["role"] == "gesture_description" for call in calls))
            self.assertTrue(any(call["role"] == "intent_from_gesture" for call in calls))
            self.assertTrue(any(call["role"] == "judge" for call in calls))
            report = json.loads((tmp_path / "detailed_report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["modes"], ["single", "two_stage"])
            self.assertEqual(len(report["samples"]), 3)
            self.assertTrue(all(isinstance(call.get("latency_ms"), (int, float)) for call in report["calls"]))
        finally:
            if tmp_path.exists():
                shutil.rmtree(tmp_path)

    def test_runner_video_only_and_all_modes(self) -> None:
        samples = load_dataset(Path("examples/dataset.jsonl"))
        tmp_path = Path(".tmp-tests") / f"runner-{uuid.uuid4().hex}"
        try:
            tmp_path.mkdir(parents=True, exist_ok=False)

            summary = run_evaluation(
                samples=samples,
                model_client=MockMultimodalClient(),
                judge=MockJudge(),
                mode="all",
                output_dir=tmp_path,
            )

            self.assertEqual(summary["total_results"], 9)
            self.assertEqual(set(summary["by_mode"]), {"single", "two_stage", "video_only"})
            self.assertEqual(summary["call_count"], 21)
            self.assertIn("total_latency_ms", summary)
            self.assertIn("average_result_latency_ms", summary)

            calls = [
                json.loads(line)
                for line in (tmp_path / "call_logs.jsonl").read_text(encoding="utf-8").strip().splitlines()
            ]
            video_only_targets = [
                call
                for call in calls
                if call["metadata"].get("mode") == "video_only" and call["role"] != "judge"
            ]
            self.assertEqual(len(video_only_targets), 3)
            self.assertTrue(all(call["metadata"].get("screenshot_path") is None for call in video_only_targets))
            self.assertTrue(all(call["role"] == "video_only_intent" for call in video_only_targets))

            report = json.loads((tmp_path / "detailed_report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["modes"], ["single", "two_stage", "video_only"])
            self.assertTrue(all("input" in call and "output" in call for call in report["calls"]))
        finally:
            if tmp_path.exists():
                shutil.rmtree(tmp_path)

    def test_openrouter_only_mode_expands_to_current_default_composite_modes(self) -> None:
        self.assertEqual(expand_modes("openrouter_only"), ["single", "two_stage"])

    def test_runner_reports_progress_after_each_result(self) -> None:
        samples = load_dataset(Path("examples/dataset.jsonl"))[:1]
        tmp_path = Path(".tmp-tests") / f"runner-progress-{uuid.uuid4().hex}"
        updates = []
        try:
            tmp_path.mkdir(parents=True, exist_ok=False)

            run_evaluation(
                samples=samples,
                model_client=MockMultimodalClient(),
                judge=MockJudge(),
                modes=["single", "video_only"],
                output_dir=tmp_path,
                progress_callback=updates.append,
            )
        finally:
            if tmp_path.exists():
                shutil.rmtree(tmp_path)

        self.assertEqual([item["completed"] for item in updates], [1, 2])
        self.assertEqual([item["total"] for item in updates], [2, 2])
        self.assertEqual({item["current_mode"] for item in updates}, {"single", "video_only"})

    def test_failed_target_calls_still_record_complete_timing(self) -> None:
        samples = load_dataset(Path("examples/dataset.jsonl"))[:1]
        tmp_path = Path(".tmp-tests") / f"runner-failed-call-{uuid.uuid4().hex}"
        try:
            tmp_path.mkdir(parents=True, exist_ok=False)

            summary = run_evaluation(
                samples=samples,
                model_client=FailingMultimodalClient(),
                judge=MockJudge(),
                mode="single",
                output_dir=tmp_path,
            )

            calls = [
                json.loads(line)
                for line in (tmp_path / "call_logs.jsonl").read_text(encoding="utf-8").strip().splitlines()
            ]
            target_call = next(call for call in calls if call["role"] == "single_stage")
            report = json.loads((tmp_path / "detailed_report.json").read_text(encoding="utf-8"))
            report_target_call = report["samples"][0]["results"]["single"]["target_calls"][0]

            self.assertEqual(summary["by_mode"]["single"]["failed_target_calls"], 1)
            self.assertIsNotNone(target_call["error"])
            self.assertIsInstance(target_call["latency_ms"], (int, float))
            self.assertTrue(target_call["started_at"])
            self.assertTrue(target_call["ended_at"])
            self.assertEqual(report_target_call["latency_ms"], target_call["latency_ms"])
            self.assertEqual(report_target_call["output"]["error"], target_call["error"])
        finally:
            if tmp_path.exists():
                shutil.rmtree(tmp_path)

    def test_invalid_target_response_is_not_judged_as_successful_evaluation(self) -> None:
        samples = load_dataset(Path("examples/dataset.jsonl"))[:1]
        tmp_path = Path(".tmp-tests") / f"runner-invalid-response-{uuid.uuid4().hex}"
        judge = CountingJudge()
        try:
            tmp_path.mkdir(parents=True, exist_ok=False)

            summary = run_evaluation(
                samples=samples,
                model_client=InvalidTextMultimodalClient(),
                judge=judge,
                mode="single",
                output_dir=tmp_path,
            )

            results = [
                json.loads(line)
                for line in (tmp_path / "results.jsonl").read_text(encoding="utf-8").strip().splitlines()
            ]
            calls = [
                json.loads(line)
                for line in (tmp_path / "call_logs.jsonl").read_text(encoding="utf-8").strip().splitlines()
            ]

            self.assertEqual(judge.call_count, 0)
            self.assertEqual(summary["target_status"], "failed")
            self.assertIn("response does not contain a JSON object", summary["target_error"])
            self.assertEqual(summary["by_mode"]["single"]["failed_target_calls"], 1)
            self.assertEqual(summary["by_mode"]["single"]["wrong"], 1)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["role"], "single_stage")
            self.assertIn("response does not contain a JSON object", calls[0]["error"])
            self.assertEqual(results[0]["judge"]["score"], "wrong")
            self.assertIn("Target model failed before producing a valid prediction", results[0]["judge"]["reason"])
            self.assertEqual(results[0]["judge_call_request_id"], "")
        finally:
            if tmp_path.exists():
                shutil.rmtree(tmp_path)


class FailingMultimodalClient:
    provider = "failing"
    model = "failing-model"

    def infer(
        self,
        prompt: str,
        video_path: Path | None,
        screenshot_path: Path | None,
        role: str,
        prompt_version: str,
        metadata: dict[str, object] | None = None,
    ) -> ModelCallResult:
        def call_fn() -> str:
            raise RuntimeError("simulated target failure")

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


class InvalidTextMultimodalClient:
    provider = "invalid-text"
    model = "latency-only"

    def infer(
        self,
        prompt: str,
        video_path: Path | None,
        screenshot_path: Path | None,
        role: str,
        prompt_version: str,
        metadata: dict[str, object] | None = None,
    ) -> ModelCallResult:
        def call_fn() -> str:
            return "93.971 ms"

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


class CountingJudge(MockJudge):
    def __init__(self) -> None:
        super().__init__()
        self.call_count = 0

    def judge(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        self.call_count += 1
        return super().judge(*args, **kwargs)


if __name__ == "__main__":
    unittest.main()
