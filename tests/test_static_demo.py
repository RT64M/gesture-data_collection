from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
DEMO_DIR = ROOT / "docs" / "demo"


class StaticPublicDemoTests(unittest.TestCase):
    def test_demo_files_are_present_and_linked(self) -> None:
        html = (DEMO_DIR / "index.html").read_text(encoding="utf-8")

        self.assertIn('lang="en"', html)
        self.assertIn("styles.css", html)
        self.assertIn("demo.js", html)
        self.assertIn("../images/sample-calendar.png", html)

    def test_demo_is_english_only(self) -> None:
        combined = "\n".join(
            path.read_text(encoding="utf-8")
            for path in [
                DEMO_DIR / "index.html",
                DEMO_DIR / "styles.css",
                DEMO_DIR / "demo.js",
            ]
        )

        self.assertIsNone(re.search(r"[\u4e00-\u9fff]", combined))
        self.assertIn("Cross Evaluation", combined)
        self.assertIn("Questionnaire", combined)
        self.assertIn("Upload Preview", combined)

    def test_demo_reuses_the_collection_clip_without_network_upload(self) -> None:
        script = (DEMO_DIR / "demo.js").read_text(encoding="utf-8")

        self.assertIn("recordedVideoUrl", script)
        self.assertIn("crossClip.src = state.recordedVideoUrl", script)
        self.assertNotIn("fetch(", script)
        self.assertNotIn("XMLHttpRequest", script)
        self.assertNotIn("sendBeacon", script)


if __name__ == "__main__":
    unittest.main()
