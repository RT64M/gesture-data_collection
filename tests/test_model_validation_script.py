from __future__ import annotations

import unittest

from scripts.validate_model_pool import _model_entries


class ModelValidationScriptTests(unittest.TestCase):
    def test_model_entries_include_current_default_targets(self) -> None:
        entries = _model_entries("gpt,gemini,qwen,deepseek,openrouter", targets_only=True, include_models=[])

        self.assertIn({"provider": "qwen", "model": "qwen3-vl-8b-instruct"}, entries)
        self.assertIn({"provider": "gemini", "model": "gemma-4-26b-a4b-it"}, entries)
        self.assertNotIn({"provider": "gpt", "model": "gpt-5.5-pro"}, entries)

    def test_model_entries_dedupe_extra_models(self) -> None:
        entries = _model_entries("qwen", targets_only=True, include_models=["qwen:qwen3-vl-8b-instruct"])

        matching = [entry for entry in entries if entry == {"provider": "qwen", "model": "qwen3-vl-8b-instruct"}]
        self.assertEqual(len(matching), 1)

    def test_gemini_pro_validation_uses_independent_env_key(self) -> None:
        from scripts.validate_model_pool import _validate_entry

        result = _validate_entry(
            {"provider": "gemini", "model": "gemini-3.1-pro-preview"},
            sample=None,
            timeout=1,
            max_retries=0,
            text_only=True,
            dry_run=False,
        )

        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["api_key_env"], "GOOGLE_GEMINI_API_KEY")
        self.assertEqual(result["reason"], "missing GOOGLE_GEMINI_API_KEY")

    def test_openrouter_validation_uses_openrouter_env_key(self) -> None:
        from scripts.validate_model_pool import _validate_entry

        result = _validate_entry(
            {"provider": "openrouter", "model": "openai/gpt-5.1"},
            sample=None,
            timeout=1,
            max_retries=0,
            text_only=True,
            dry_run=False,
        )

        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["api_key_env"], "OPENROUTER_API_KEY")
        self.assertEqual(result["reason"], "missing OPENROUTER_API_KEY")


if __name__ == "__main__":
    unittest.main()
