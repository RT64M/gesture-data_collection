import unittest

from gesture_eval.judge import MockJudge
from gesture_eval.models.base import extract_json_object
from gesture_eval.prompts import PROMPT_DIR, judge_prompt, single_stage_prompt
from gesture_eval.schema import load_dataset


class ParsingAndJudgeTests(unittest.TestCase):
    def test_extract_json_object_from_fenced_response(self) -> None:
        parsed = extract_json_object('```json\n{"predicted_intent": "select A", "confidence": 0.9}\n```')

        self.assertEqual(parsed["predicted_intent"], "select A")
        self.assertEqual(parsed["confidence"], 0.9)

    def test_mock_judge_returns_valid_score(self) -> None:
        sample = load_dataset("examples/dataset.jsonl")[0]
        judge = MockJudge()

        result = judge.judge(
            sample=sample,
            mode="single",
            predicted_gesture_description="The user points at a card.",
            predicted_intent="Select the top-left person card.",
            raw_response='{"predicted_intent": "Select the top-left person card."}',
        )

        self.assertIn(result.score, {"correct", "partial", "wrong"})
        self.assertEqual(result.call.role, "judge")

    def test_prompts_are_loaded_from_template_files(self) -> None:
        sample = load_dataset("examples/dataset.jsonl")[0]

        self.assertTrue((PROMPT_DIR / "single_stage.md").is_file())
        self.assertIn(sample.sample_id, single_stage_prompt(sample))

    def test_judge_prompt_uses_lenient_intent_equivalence_rules(self) -> None:
        sample = load_dataset("examples/dataset.jsonl")[0]

        prompt = judge_prompt(
            sample=sample,
            mode="single",
            predicted_gesture_description="The user points to the target area.",
            predicted_intent="Open the relevant item.",
            raw_response='{"predicted_intent": "Open the relevant item."}',
        )

        self.assertIn("Intent equivalence is the primary criterion", prompt)
        self.assertIn("reasonable generalization", prompt)
        self.assertIn("minor target granularity differences", prompt)
        self.assertIn("Do not require exact wording", prompt)
        self.assertIn("opposite operation", prompt)

    def test_judge_prompt_and_mock_judge_score_only_intent_not_gesture(self) -> None:
        sample = load_dataset("examples/dataset.jsonl")[0]
        judge = MockJudge()

        result = judge.judge(
            sample=sample,
            mode="single",
            predicted_gesture_description="The user swipes in the opposite direction on the wrong side of the screen.",
            predicted_intent=sample.ground_truth_intent,
            raw_response='{"predicted_intent": "Select the top-left person card."}',
        )
        prompt = str(result.call.metadata.get("prompt") or "")

        self.assertEqual(result.score, "correct")
        self.assertIn("Only compare the predicted intent against the ground truth intent", prompt)
        self.assertIn("Do not score the gesture description", prompt)
        self.assertIn("Debug-only gesture context", prompt)


if __name__ == "__main__":
    unittest.main()
