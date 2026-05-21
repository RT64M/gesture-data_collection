from __future__ import annotations

from pathlib import Path
import argparse
import json

from gesture_eval.factory import RunConfig, build_judge, build_model_client
from gesture_eval.providers import openrouter_model_for
from gesture_eval.runner import RUN_MODES, normalize_modes, requests_openrouter_only, run_evaluation
from gesture_eval.schema import load_dataset


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Evaluate multimodal gesture intent understanding.")
    parser.add_argument("--dataset", required=True, help="Path to JSONL dataset manifest.")
    parser.add_argument("--target-model", required=True, help="Target multimodal model name.")
    parser.add_argument("--provider", choices=["api", "gpt", "gemini", "qwen", "deepseek", "openrouter", "ollama", "mock"], required=True)
    parser.add_argument("--mode", choices=sorted(RUN_MODES), default="both")
    parser.add_argument("--output-dir", default="runs/latest")
    parser.add_argument("--api-base-url", default="https://api.openai.com/v1")
    parser.add_argument("--api-key-env", default="MULTIMODAL_API_KEY")
    parser.add_argument("--ollama-base-url", default="http://localhost:11434")
    parser.add_argument("--judge-provider", choices=["gpt", "gemini", "qwen", "deepseek", "openrouter", "ollama", "mock"], default="deepseek")
    parser.add_argument("--judge-model", default="deepseek-v4-pro")
    parser.add_argument("--deepseek-base-url", default="https://api.deepseek.com")
    parser.add_argument("--deepseek-api-key-env", default="DEEPSEEK_API_KEY")
    parser.add_argument("--judge-api-key-env", default="JUDGE_API_KEY")
    parser.add_argument("--request-timeout", type=float, default=120)
    parser.add_argument("--max-retries", type=int, default=2)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    samples = load_dataset(args.dataset)
    openrouter_only = requests_openrouter_only(mode=args.mode)
    provider = "openrouter" if openrouter_only else args.provider
    target_model = openrouter_model_for(args.provider, args.target_model) if openrouter_only else args.target_model
    judge_provider = args.judge_provider
    judge_model = args.judge_model
    config = RunConfig(
        provider=provider,
        target_model=target_model,
        judge_provider=judge_provider,
        judge_model=judge_model,
        api_base_url=args.api_base_url,
        api_key_env=args.api_key_env,
        ollama_base_url=args.ollama_base_url,
        deepseek_base_url=args.deepseek_base_url,
        deepseek_api_key_env=args.deepseek_api_key_env,
        judge_api_key_env=args.judge_api_key_env,
        request_timeout=args.request_timeout,
        max_retries=args.max_retries,
    )
    model_client = build_model_client(config)
    judge = build_judge(config)
    modes = normalize_modes(mode=args.mode)
    summary = run_evaluation(
        samples=samples,
        model_client=model_client,
        judge=judge,
        modes=modes,
        output_dir=Path(args.output_dir),
        config={
            "provider": provider,
            "target_model": target_model,
            "judge_provider": judge_provider,
            "judge_model": judge_model,
            "mode_preset": args.mode if openrouter_only else "",
            "original_provider": args.provider if openrouter_only else "",
            "original_target_model": args.target_model if openrouter_only and target_model != args.target_model else "",
            "original_judge_provider": "",
            "original_judge_model": "",
        },
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
