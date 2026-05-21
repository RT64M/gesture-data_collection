from __future__ import annotations

from pathlib import Path
import argparse
import json

from gesture_eval.screenshot_provider import (
    DEFAULT_DEEPSEEK_BASE_URL,
    DEFAULT_DEEPSEEK_BASE_URL_ENV,
    DEFAULT_IMAGE_MODEL,
    DEFAULT_OPENAI_COMPAT_BASE_URL_ENV,
    DEFAULT_OPENAI_BASE_URL,
    DEFAULT_PROMPT_MODEL,
    MockImageClient,
    MockPromptClient,
    ScreenshotGenerationWorkflow,
    ScreenshotWorkflowConfig,
    env_default,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate AI screenshots for gesture collection tasks.")
    parser.add_argument("--core-intent", required=True, help="Natural-language action the screenshot should support.")
    parser.add_argument("--output-dir", default="runs/generated_screenshots")
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--ui-category", action="append", default=[], help="Repeatable UI category hint.")
    parser.add_argument("--person-category", action="append", default=[], help="Repeatable person or role category hint.")
    parser.add_argument("--system-os", default="windows")
    parser.add_argument("--noise-count", type=int, default=1)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--use-prompt-model", action="store_true", help="Use DeepSeek or another chat model to refine the initial prompt.")
    parser.add_argument("--prompt-provider", default="deepseek")
    parser.add_argument("--prompt-model", default=DEFAULT_PROMPT_MODEL)
    parser.add_argument("--prompt-base-url", default=None)
    parser.add_argument("--prompt-api-key-env", default="MULTIMODAL_API_KEY")
    parser.add_argument("--image-model", default=DEFAULT_IMAGE_MODEL)
    parser.add_argument("--image-base-url", default=None)
    parser.add_argument("--image-api-key-env", default="MULTIMODAL_API_KEY")
    parser.add_argument("--image-size", default="1536x1024")
    parser.add_argument("--image-quality", default="medium")
    parser.add_argument("--request-timeout", type=float, default=120)
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--mock", action="store_true", help="Use offline mock prompt/image clients for tests and dry runs.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.count < 1:
        raise SystemExit("--count must be at least 1")
    config = ScreenshotWorkflowConfig(
        output_dir=Path(args.output_dir),
        count=args.count,
        image_model=args.image_model,
        image_size=args.image_size,
        image_quality=args.image_quality,
        image_base_url=args.image_base_url or env_default(DEFAULT_OPENAI_COMPAT_BASE_URL_ENV, DEFAULT_OPENAI_BASE_URL),
        image_api_key_env=args.image_api_key_env,
        prompt_provider=args.prompt_provider,
        prompt_model=args.prompt_model,
        prompt_base_url=args.prompt_base_url or env_default(DEFAULT_DEEPSEEK_BASE_URL_ENV, DEFAULT_DEEPSEEK_BASE_URL),
        prompt_api_key_env=args.prompt_api_key_env,
        use_prompt_model=args.use_prompt_model,
        system_os=args.system_os,
        seed=args.seed,
        noise_count=args.noise_count,
        timeout_seconds=args.request_timeout,
        max_retries=args.max_retries,
    )
    workflow = ScreenshotGenerationWorkflow(
        config,
        prompt_client=MockPromptClient() if args.mock else None,
        image_client=MockImageClient() if args.mock else None,
    )
    results = workflow.generate(
        core_intent=args.core_intent,
        ui_categories=list(args.ui_category),
        person_categories=list(args.person_category),
    )
    summary = {
        "count": len(results),
        "screenshots": [
            {
                "screenshot_path": str(item.screenshot_path),
                "prompt_path": str(item.prompt_path),
                "manifest_path": str(item.manifest_path),
                "sample_id": item.metadata["sample_id"],
                "noise": [noise["noise_id"] for noise in item.metadata["noise"]],
            }
            for item in results
        ],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
