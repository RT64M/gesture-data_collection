from pathlib import Path
import json
import shutil
import unittest
import uuid

from gesture_eval.screenshot_cli import main as screenshot_main
from gesture_eval.screenshot_provider import (
    MockImageClient,
    MockPromptClient,
    OpenAIImageClient,
    ScreenshotGenerationWorkflow,
    ScreenshotRequest,
    ScreenshotWorkflowConfig,
    WorkflowScreenshotProvider,
    _api_url,
    build_initial_prompt,
)


class ScreenshotGenerationWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(".tmp-tests") / f"screenshot-workflow-{uuid.uuid4().hex}"
        self.root.mkdir(parents=True, exist_ok=False)

    def tearDown(self) -> None:
        if self.root.exists():
            shutil.rmtree(self.root)

    def test_initial_prompt_contains_core_intent_and_noise(self) -> None:
        prompt = build_initial_prompt(
            core_intent="open the selected user's profile",
            ui_categories=["people_grid"],
            person_categories=["team member"],
            system_os="mac",
            noise_items=[{"instruction": "include a small notification", "noise_id": "popup"}],
        )

        self.assertIn("open the selected user's profile", prompt)
        self.assertIn("people_grid", prompt)
        self.assertIn("include a small notification", prompt)
        self.assertIn("primary focus should be a browser window", prompt)
        self.assertIn("VS Code", prompt)
        self.assertIn("terminal", prompt)
        self.assertIn("top menu bar", prompt)
        self.assertIn("Dock", prompt)
        self.assertIn("Avoid watermarks", prompt)
        self.assertIn("not a clean UI mockup", prompt)

    def test_workflow_writes_png_prompt_and_manifest_with_mock_clients(self) -> None:
        workflow = ScreenshotGenerationWorkflow(
            ScreenshotWorkflowConfig(output_dir=self.root, count=2, seed=7, noise_count=2, use_prompt_model=True),
            prompt_client=MockPromptClient(),
            image_client=MockImageClient(),
        )

        results = workflow.generate(core_intent="select the second card", ui_categories=["card_grid"])

        self.assertEqual(len(results), 2)
        for result in results:
            self.assertTrue(result.screenshot_path.read_bytes().startswith(b"\x89PNG"))
            self.assertTrue(result.prompt_path.is_file())
            manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["screen_source"], "ai_generated")
            self.assertEqual(manifest["screen_generator_version"], "gpt_image")
            self.assertEqual(manifest["prompt_provider"], "mock")
            self.assertEqual(len(manifest["noise"]), 2)

    def test_provider_adapter_returns_screenshot_result(self) -> None:
        workflow = ScreenshotGenerationWorkflow(
            ScreenshotWorkflowConfig(output_dir=self.root, count=1, seed=3),
            prompt_client=MockPromptClient(),
            image_client=MockImageClient(),
        )
        provider = WorkflowScreenshotProvider(workflow)

        result = provider.create(
            ScreenshotRequest(
                sample_id="manual-request",
                ui_categories=["settings"],
                person_categories=[],
                config={"core_intent": "turn on notifications"},
            )
        )

        self.assertTrue(result.screenshot_path.is_file())
        self.assertEqual(result.screen_source, "ai_generated")
        self.assertEqual(result.screen_generator_version, "gpt_image")
        self.assertEqual(result.metadata["request_sample_id"], "manual-request")

    def test_cli_generates_mock_screenshot(self) -> None:
        exit_code = screenshot_main(
            [
                "--core-intent",
                "archive the highlighted email",
                "--output-dir",
                str(self.root),
                "--count",
                "1",
                "--ui-category",
                "email",
                "--mock",
                "--use-prompt-model",
                "--seed",
                "11",
            ]
        )

        self.assertEqual(exit_code, 0)
        manifests = list(self.root.glob("*.json"))
        images = list(self.root.glob("*.png"))
        self.assertEqual(len(manifests), 1)
        self.assertEqual(len(images), 1)
        manifest = json.loads(manifests[0].read_text(encoding="utf-8"))
        self.assertEqual(manifest["core_intent"], "archive the highlighted email")

    def test_openai_compatible_url_accepts_v1_or_root_base_url(self) -> None:
        self.assertEqual(_api_url("https://api.sharesai.xyz", "images/generations"), "https://api.sharesai.xyz/v1/images/generations")
        self.assertEqual(_api_url("https://api.sharesai.xyz/v1", "images/generations"), "https://api.sharesai.xyz/v1/images/generations")
        client = OpenAIImageClient(base_url="https://api.sharesai.xyz")
        self.assertEqual(client.base_url, "https://api.sharesai.xyz")


if __name__ == "__main__":
    unittest.main()
