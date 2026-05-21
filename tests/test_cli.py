import json
from pathlib import Path
import shutil
import unittest
import uuid
from unittest.mock import patch

from gesture_eval.cli import main


class CliTests(unittest.TestCase):
    def test_cli_supports_mock_provider_and_judge(self) -> None:
        output_dir = Path(".tmp-tests") / f"cli-mock-{uuid.uuid4().hex}"
        try:
            exit_code = main(
                [
                    "--dataset",
                    "examples/dataset.jsonl",
                    "--target-model",
                    "mock-vlm",
                    "--provider",
                    "mock",
                    "--mode",
                    "both",
                    "--judge-provider",
                    "mock",
                    "--judge-model",
                    "mock-judge",
                    "--output-dir",
                    str(output_dir),
                ]
            )

            self.assertEqual(exit_code, 0)
            summary = json.loads((output_dir / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["total_results"], 6)
            self.assertEqual(set(summary["by_mode"]), {"single", "two_stage"})
        finally:
            if output_dir.exists():
                shutil.rmtree(output_dir)

    def test_cli_openrouter_only_routes_target_through_openrouter_and_keeps_deepseek_judge(self) -> None:
        with patch("gesture_eval.cli.build_model_client") as build_model, patch("gesture_eval.cli.build_judge") as build_judge, patch("gesture_eval.cli.run_evaluation") as run_eval:
            build_model.return_value = object()
            build_judge.return_value = object()
            run_eval.return_value = {"total_results": 0, "by_mode": {}}

            exit_code = main(
                [
                    "--dataset",
                    "examples/dataset.jsonl",
                    "--target-model",
                    "qwen3.5-flash",
                    "--provider",
                    "qwen",
                    "--mode",
                    "openrouter_only",
                    "--judge-provider",
                    "deepseek",
                    "--judge-model",
                    "deepseek-v4-pro",
                    "--output-dir",
                    str(Path(".tmp-tests") / f"cli-openrouter-only-{uuid.uuid4().hex}"),
                ]
            )

        self.assertEqual(exit_code, 0)
        model_config = build_model.call_args.args[0]
        judge_config = build_judge.call_args.args[0]
        self.assertEqual(model_config.provider, "openrouter")
        self.assertEqual(model_config.target_model, "qwen/qwen3.5-flash-02-23")
        self.assertEqual(judge_config.judge_provider, "deepseek")
        self.assertEqual(judge_config.judge_model, "deepseek-v4-pro")
        self.assertEqual(run_eval.call_args.kwargs["modes"], ["single", "two_stage"])
        self.assertEqual(run_eval.call_args.kwargs["config"]["mode_preset"], "openrouter_only")
        self.assertEqual(run_eval.call_args.kwargs["config"]["original_target_model"], "qwen3.5-flash")
        self.assertEqual(run_eval.call_args.kwargs["config"]["original_judge_provider"], "")
        self.assertEqual(run_eval.call_args.kwargs["config"]["original_judge_model"], "")


if __name__ == "__main__":
    unittest.main()
