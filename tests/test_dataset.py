from pathlib import Path
import unittest

from gesture_eval.schema import load_dataset


class DatasetTests(unittest.TestCase):
    def test_load_example_dataset(self) -> None:
        samples = load_dataset(Path("examples/dataset.jsonl"))

        self.assertEqual(len(samples), 3)
        self.assertEqual(samples[0].sample_id, "sample_001")
        self.assertTrue(samples[0].gesture_possible)
        self.assertTrue(samples[0].video_path.is_file())
        self.assertTrue(samples[0].screenshot_path.is_file())
        self.assertTrue(samples[0].ground_truth_intent)


if __name__ == "__main__":
    unittest.main()
