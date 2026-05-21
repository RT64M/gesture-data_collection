from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import threading
import unittest
import uuid

from gesture_eval.api_keys import is_valid_api_key_value
from gesture_eval.models.gemini_api import GeminiMultimodalClient
from gesture_eval.models.openai_api import OpenAICompatibleMultimodalClient
from gesture_eval.models.openai_responses import OpenAIResponsesMultimodalClient
from gesture_eval.factory import RunConfig, build_model_client
from gesture_eval.providers import api_key_env_candidates_for_provider, api_key_env_for_model, base_url_for_model, list_ollama_models, list_openai_compatible_models, list_provider_models, openrouter_model_for


class ProviderModelListingTests(unittest.TestCase):
    def test_list_openai_compatible_models(self) -> None:
        server, base_url = _start_json_server({"/models": {"data": [{"id": "model-b"}, {"id": "model-a"}]}})
        try:
            models = list_openai_compatible_models(base_url, api_key="test-key")
        finally:
            server.shutdown()
            server.server_close()

        self.assertEqual(models, ["model-a", "model-b"])

    def test_list_ollama_models(self) -> None:
        server, base_url = _start_json_server({"/api/tags": {"models": [{"name": "llava:latest"}, {"model": "qwen2.5vl"}]}})
        try:
            models = list_ollama_models(base_url)
        finally:
            server.shutdown()
            server.server_close()

        self.assertEqual(models, ["llava:latest", "qwen2.5vl"])

    def test_hosted_model_candidates_are_available_without_api_keys(self) -> None:
        self.assertIn("qwen3.5-flash", list_provider_models(provider="qwen"))
        self.assertIn("qwen3.5-plus", list_provider_models(provider="qwen"))
        self.assertIn("qwen3-vl-8b-instruct", list_provider_models(provider="qwen"))
        self.assertIn("gemma-4-26b-a4b-it", list_provider_models(provider="gemini"))
        self.assertIn("gemini-3.1-pro-preview", list_provider_models(provider="gemini"))
        self.assertIn("gemini-3-flash-preview", list_provider_models(provider="gemini"))
        self.assertIn("gpt-5.5-pro", list_provider_models(provider="gpt"))
        self.assertIn("openai/gpt-5.1", list_provider_models(provider="openrouter"))

    def test_openrouter_uses_openai_compatible_config(self) -> None:
        client = build_model_client(RunConfig(provider="openrouter", target_model="openai/gpt-5.1"))

        self.assertIsInstance(client, OpenAICompatibleMultimodalClient)
        self.assertEqual(client.provider, "openrouter")
        self.assertEqual(client.base_url, "https://openrouter.ai/api/v1")
        self.assertEqual(client.api_key_env, "OPENROUTER_API_KEY")
        self.assertEqual(api_key_env_for_model("openrouter", "openai/gpt-5.1"), "OPENROUTER_API_KEY")
        self.assertEqual(base_url_for_model("openrouter", "openai/gpt-5.1"), "https://openrouter.ai/api/v1")

    def test_openrouter_401_explains_api_key_header_context(self) -> None:
        server, base_url = _start_json_server({"/chat/completions": {"error": {"message": "Missing Authentication header", "code": 401}}}, status=401)
        try:
            client = OpenAICompatibleMultimodalClient(
                model="qwen/qwen3-vl-8b-instruct",
                base_url=base_url,
                api_key="sk-or-v1-test",
                provider="openrouter",
            )
            result = client.infer(
                prompt="Return strict JSON only: {}",
                video_path=None,
                screenshot_path=None,
                role="target",
                prompt_version="test",
            )
        finally:
            server.shutdown()
            server.server_close()

        self.assertIsNotNone(result.call.error)
        self.assertIn("OpenRouter rejected the request as unauthenticated", result.call.error)
        self.assertIn("OPENROUTER_API_KEY", result.call.error)

    def test_url_values_are_not_valid_api_keys(self) -> None:
        self.assertFalse(is_valid_api_key_value("https://docs.google.com/document/d/example"))
        self.assertFalse(is_valid_api_key_value("http://openrouter.ai/api/v1"))
        self.assertTrue(is_valid_api_key_value("sk-or-v1-example-token"))

    def test_openrouter_model_aliases_keep_current_default_target_identity(self) -> None:
        self.assertEqual(openrouter_model_for("qwen", "qwen3.5-flash"), "qwen/qwen3.5-flash-02-23")
        self.assertEqual(openrouter_model_for("qwen", "qwen3.5-plus"), "qwen/qwen3.5-plus-20260420")
        self.assertEqual(openrouter_model_for("qwen", "qwen3-vl-8b-instruct"), "qwen/qwen3-vl-8b-instruct")
        self.assertEqual(openrouter_model_for("gemini", "gemma-4-26b-a4b-it"), "google/gemma-4-26b-a4b-it")
        self.assertEqual(openrouter_model_for("gemini", "gemini-3.1-pro-preview"), "google/gemini-3.1-pro-preview")
        self.assertEqual(openrouter_model_for("gemini", "gemini-3-flash-preview"), "google/gemini-3-flash-preview")
        self.assertEqual(openrouter_model_for("deepseek", "deepseek-v4-pro"), "deepseek/deepseek-v4-pro")
        self.assertEqual(openrouter_model_for("openrouter", "qwen/qwen3-vl-8b-instruct"), "qwen/qwen3-vl-8b-instruct")

    def test_qwen_video_uses_video_url_part(self) -> None:
        import gesture_eval.models.openai_api as openai_api

        root = Path(".tmp-tests") / f"qwen-video-{uuid.uuid4().hex}"
        original_qwen_video_data_url = openai_api.qwen_video_data_url
        try:
            openai_api.qwen_video_data_url = lambda path: "data:video/mp4;base64,converted"
            root.mkdir(parents=True, exist_ok=False)
            video_path = root / "gesture.webm"
            video_path.write_bytes(b"webm bytes")
            client = OpenAICompatibleMultimodalClient(
                model="qwen3.5-flash",
                base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
                provider="qwen",
            )

            parts = client._content_parts("prompt", video_path, None)
            payload = client._chat_payload("prompt", video_path, None)
        finally:
            openai_api.qwen_video_data_url = original_qwen_video_data_url
            if root.exists():
                shutil.rmtree(root)

        self.assertEqual(parts[1]["type"], "video_url")
        self.assertEqual(parts[1]["video_url"], {"url": "data:video/mp4;base64,converted", "fps": 2.0})
        self.assertFalse(payload["enable_thinking"])

    def test_gemini_video_uses_image_url_blob_for_openai_compatibility(self) -> None:
        root = Path(".tmp-tests") / f"gemini-video-{uuid.uuid4().hex}"
        try:
            root.mkdir(parents=True, exist_ok=False)
            video_path = root / "gesture.webm"
            video_path.write_bytes(b"webm bytes")
            client = OpenAICompatibleMultimodalClient(
                model="gemini-2.5-flash",
                base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                provider="gemini",
            )

            parts = client._content_parts("prompt", video_path, None)
        finally:
            if root.exists():
                shutil.rmtree(root)

        self.assertEqual(parts[1]["type"], "image_url")
        self.assertTrue(parts[1]["image_url"]["url"].startswith("data:video/webm;base64,"))

    def test_gemini_native_payload_uses_inline_video(self) -> None:
        root = Path(".tmp-tests") / f"gemini-native-{uuid.uuid4().hex}"
        try:
            root.mkdir(parents=True, exist_ok=False)
            screenshot_path = root / "screen.png"
            screenshot_path.write_bytes(b"png bytes")
            video_path = root / "gesture.webm"
            video_path.write_bytes(b"webm bytes")
            client = GeminiMultimodalClient(model="gemini-3-flash-preview")

            payload = client._generate_content_payload("prompt", video_path, screenshot_path)
        finally:
            if root.exists():
                shutil.rmtree(root)

        parts = payload["contents"][0]["parts"]
        self.assertEqual(parts[1]["inline_data"]["mime_type"], "image/png")
        self.assertEqual(parts[2]["inline_data"]["mime_type"], "video/webm")
        self.assertEqual(parts[2]["videoMetadata"], {"fps": 1.0})
        self.assertEqual(payload["generationConfig"]["response_mime_type"], "application/json")

    def test_gemini_pro_uses_independent_third_party_config(self) -> None:
        client = build_model_client(RunConfig(provider="gemini", target_model="gemini-3.1-pro-preview"))

        self.assertIsInstance(client, GeminiMultimodalClient)
        self.assertEqual(client.base_url, "https://api.sharesai.xyz/v1beta")
        self.assertEqual(client.api_key_env, "GOOGLE_GEMINI_API_KEY")
        self.assertEqual(api_key_env_for_model("gemini", "gemini-3.1-pro-preview"), "GOOGLE_GEMINI_API_KEY")
        self.assertEqual(base_url_for_model("gemini", "gemini-3.1-pro-preview"), "https://api.sharesai.xyz/v1beta")

    def test_gemini_flash_keeps_official_config(self) -> None:
        client = build_model_client(RunConfig(provider="gemini", target_model="gemini-3-flash-preview"))

        self.assertIsInstance(client, GeminiMultimodalClient)
        self.assertEqual(client.base_url, "https://generativelanguage.googleapis.com/v1beta")
        self.assertEqual(client.api_key_env, "GEMINI_API_KEY")

    def test_gemma_native_payload_uses_sampled_video_frames(self) -> None:
        class StaticFrameGeminiClient(GeminiMultimodalClient):
            def _video_frame_inline_data(self, video_path: Path) -> list[dict[str, str]]:
                return [{"mime_type": "image/jpeg", "data": "abc123"}]

        root = Path(".tmp-tests") / f"gemma-native-{uuid.uuid4().hex}"
        try:
            root.mkdir(parents=True, exist_ok=False)
            video_path = root / "gesture.webm"
            video_path.write_bytes(b"webm bytes")
            client = StaticFrameGeminiClient(model="gemma-4-26b-a4b-it")

            payload = client._generate_content_payload("prompt", video_path, None)
        finally:
            if root.exists():
                shutil.rmtree(root)

        parts = payload["contents"][0]["parts"]
        self.assertEqual(parts[1]["text"], "The following images are sampled from the gesture video at 4 frames per second.")
        self.assertEqual(parts[2]["inline_data"], {"mime_type": "image/jpeg", "data": "abc123"})

    def test_gemma_native_sampling_matches_gemini_video_fps_without_frame_cap(self) -> None:
        import gesture_eval.models.gemini_api as gemini_api

        calls: list[dict[str, object]] = []

        def fake_video_frame_inline_data(video_path: Path, *, max_frames: int | None = 4, fps: float = 1.0) -> list[dict[str, str]]:
            calls.append({"video_path": video_path, "max_frames": max_frames, "fps": fps})
            return [{"mime_type": "image/jpeg", "data": "abc123"}]

        root = Path(".tmp-tests") / f"gemma-sampling-{uuid.uuid4().hex}"
        original_video_frame_inline_data = gemini_api.video_frame_inline_data
        try:
            gemini_api.video_frame_inline_data = fake_video_frame_inline_data
            root.mkdir(parents=True, exist_ok=False)
            video_path = root / "gesture.webm"
            video_path.write_bytes(b"webm bytes")
            client = GeminiMultimodalClient(model="gemma-4-26b-a4b-it")

            payload = client._generate_content_payload("prompt", video_path, None)
        finally:
            gemini_api.video_frame_inline_data = original_video_frame_inline_data
            if root.exists():
                shutil.rmtree(root)

        self.assertEqual(payload["contents"][0]["parts"][2]["inline_data"]["data"], "abc123")
        self.assertEqual(calls, [{"video_path": video_path, "max_frames": None, "fps": 4.0}])

    def test_openai_responses_image_payload_shape_without_video(self) -> None:
        root = Path(".tmp-tests") / f"openai-responses-{uuid.uuid4().hex}"
        try:
            root.mkdir(parents=True, exist_ok=False)
            screenshot_path = root / "screen.png"
            screenshot_path.write_bytes(b"png bytes")
            client = OpenAIResponsesMultimodalClient(model="gpt-5.5-pro", base_url="https://api.openai.com/v1")

            payload = client._responses_payload("prompt", None, screenshot_path)
        finally:
            if root.exists():
                shutil.rmtree(root)

        content = payload["input"][0]["content"]
        self.assertEqual(content[0], {"type": "input_text", "text": "prompt"})
        self.assertEqual(content[1]["type"], "input_image")
        self.assertTrue(content[1]["image_url"].startswith("data:image/png;base64,"))
        self.assertEqual(payload["text"], {"format": {"type": "json_object"}})

    def test_openai_responses_video_uses_sampled_frames(self) -> None:
        class StaticFrameOpenAIClient(OpenAIResponsesMultimodalClient):
            def _video_frame_urls(self, video_path: Path) -> list[str]:
                return ["data:image/jpeg;base64,abc123"]

        root = Path(".tmp-tests") / f"openai-frames-{uuid.uuid4().hex}"
        try:
            root.mkdir(parents=True, exist_ok=False)
            video_path = root / "gesture.mp4"
            video_path.write_bytes(b"mp4 bytes")
            client = StaticFrameOpenAIClient(model="gpt-5.5-pro", base_url="https://api.openai.com/v1")

            payload = client._responses_payload("prompt", video_path, None)
        finally:
            if root.exists():
                shutil.rmtree(root)

        content = payload["input"][0]["content"]
        self.assertEqual(content[1]["type"], "input_text")
        self.assertEqual(content[2], {"type": "input_image", "image_url": "data:image/jpeg;base64,abc123"})

    def test_openai_responses_video_sampling_uses_four_fps(self) -> None:
        import gesture_eval.models.openai_responses as openai_responses

        calls: list[dict[str, object]] = []

        def fake_video_frame_data_urls(video_path: Path, *, max_frames: int | None = 4, fps: float = 1.0) -> list[str]:
            calls.append({"video_path": video_path, "max_frames": max_frames, "fps": fps})
            return ["data:image/jpeg;base64,abc123"]

        root = Path(".tmp-tests") / f"openai-sampling-{uuid.uuid4().hex}"
        original_video_frame_data_urls = openai_responses.video_frame_data_urls
        try:
            openai_responses.video_frame_data_urls = fake_video_frame_data_urls
            root.mkdir(parents=True, exist_ok=False)
            video_path = root / "gesture.mp4"
            video_path.write_bytes(b"mp4 bytes")
            client = OpenAIResponsesMultimodalClient(model="gpt-5.5-pro", base_url="https://api.openai.com/v1")

            payload = client._responses_payload("prompt", video_path, None)
        finally:
            openai_responses.video_frame_data_urls = original_video_frame_data_urls
            if root.exists():
                shutil.rmtree(root)

        self.assertEqual(payload["input"][0]["content"][2]["image_url"], "data:image/jpeg;base64,abc123")
        self.assertEqual(calls, [{"video_path": video_path, "max_frames": 4, "fps": 4.0}])

    def test_gemini_gemma_payload_does_not_request_json_mode(self) -> None:
        client = OpenAICompatibleMultimodalClient(
            model="models/gemma-3-12b-it",
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            provider="gemini",
        )

        payload = client._chat_payload("Return strict JSON only: {}", None, None)

        self.assertNotIn("response_format", payload)

    def test_non_gemma_payload_requests_json_mode(self) -> None:
        client = OpenAICompatibleMultimodalClient(
            model="gpt-4.1-mini",
            base_url="https://api.openai.com/v1",
            provider="gpt",
        )

        payload = client._chat_payload("Return strict JSON only: {}", None, None)

        self.assertEqual(payload["response_format"], {"type": "json_object"})

    def test_provider_api_key_candidates_include_shared_key_first(self) -> None:
        self.assertEqual(api_key_env_candidates_for_provider("gpt"), ["MULTIMODAL_API_KEY", "OPENAI_API_KEY"])
        self.assertEqual(api_key_env_candidates_for_provider("deepseek"), ["MULTIMODAL_API_KEY", "DEEPSEEK_API_KEY"])
        self.assertEqual(api_key_env_candidates_for_provider("gpt", preferred_env="OPENAI_API_KEY"), ["OPENAI_API_KEY", "MULTIMODAL_API_KEY"])


def _start_json_server(routes: dict[str, dict[str, object]], status: int = 200) -> tuple[ThreadingHTTPServer, str]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            self._send_route()

        def do_POST(self) -> None:  # noqa: N802
            self._send_route()

        def _send_route(self) -> None:
            payload = routes.get(self.path)
            if payload is None:
                self.send_error(404)
                return
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    return server, f"http://{host}:{port}"


if __name__ == "__main__":
    unittest.main()
