from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT / "docs"
DEMO_DIR = ROOT / "docs" / "demo"
RESEARCHER_DIR = ROOT / "docs" / "researcher"


class StaticPublicDemoTests(unittest.TestCase):
    def test_readme_leads_with_clickable_live_demo(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")

        self.assertIn("Live Demo", readme[:1200])
        self.assertIn("https://rt64m.github.io/gesture-data_collection/", readme[:1200])
        self.assertIn("Launch the browser demo", readme[:1200])
        self.assertIn("Participant collection", readme[:1200])
        self.assertIn("Researcher console", readme[:1200])

    def test_pages_root_launches_collection_and_researcher_demos(self) -> None:
        html = (DOCS_DIR / "index.html").read_text(encoding="utf-8")

        self.assertIn('lang="en"', html)
        self.assertIn("Start Collection Demo", html)
        self.assertIn("Open Researcher Demo", html)
        self.assertIn("demo/", html)
        self.assertIn("researcher/", html)
        self.assertIn("sample-calendar.png", html)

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

    def test_researcher_demo_is_static_english_and_network_free(self) -> None:
        html = (RESEARCHER_DIR / "index.html").read_text(encoding="utf-8")
        styles = (RESEARCHER_DIR / "styles.css").read_text(encoding="utf-8")
        script = (RESEARCHER_DIR / "researcher.js").read_text(encoding="utf-8")
        combined = "\n".join([html, styles, script])

        self.assertIn('lang="en"', html)
        self.assertIn("Researcher Demo", combined)
        self.assertIn("Screenshot Library", combined)
        self.assertIn("Collection Coverage", combined)
        self.assertIn("Cross Evaluation Review", combined)
        self.assertIn("Model Evaluation Report", combined)
        self.assertIn("../demo/", html)
        self.assertIsNone(re.search(r"[\u4e00-\u9fff]", combined))
        self.assertNotIn("fetch(", script)
        self.assertNotIn("XMLHttpRequest", script)
        self.assertNotIn("sendBeacon", script)


if __name__ == "__main__":
    unittest.main()
