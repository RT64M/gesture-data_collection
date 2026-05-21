from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from gesture_eval.env import ensure_env_loaded
from gesture_eval.models.openai_api import OpenAICompatibleMultimodalClient


IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")


def _find_first(path: Path, pattern: str) -> Path | None:
    matches = sorted(path.glob(pattern))
    return matches[0] if matches else None


def _resolve_media(root: Path, video: str | None, image: str | None) -> tuple[Path, Path]:
    if video:
        video_path = Path(video)
    else:
        video_path = _find_first(root, "*.webm") or _find_first(root, "*.mp4")
        if video_path is None:
            raise FileNotFoundError("未找到 .webm/.mp4 文件，请通过 --video 指定")
    if image:
        image_path = Path(image)
    else:
        image_path = None
        for ext in IMAGE_EXTS:
            candidate = _find_first(root, f"*{ext}")
            if candidate:
                image_path = candidate
                break
        if image_path is None:
            raise FileNotFoundError("未找到图片文件，请通过 --image 指定")
    return video_path, image_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Quick Gemini call with one webm + one image.")
    parser.add_argument("--text", required=True, help="用户希望使用该手势对电脑做什么")
    parser.add_argument("--video", default="", help="webm/mp4 路径，默认使用当前目录首个视频")
    parser.add_argument("--image", default="", help="图片路径，默认使用当前目录首个图片")
    parser.add_argument("--model", default="models/gemma-3-12b-it", help="Gemini 模型名称")
    parser.add_argument("--base-url", default="https://generativelanguage.googleapis.com/v1beta/openai", help="Gemini OpenAI 兼容地址")
    parser.add_argument("--timeout", type=float, default=120, help="请求超时秒数")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    ensure_env_loaded()
    root = Path.cwd()
    video_path, image_path = _resolve_media(root, args.video or None, args.image or None)

    client = OpenAICompatibleMultimodalClient(
        model=args.model,
        base_url=args.base_url,
        api_key_env="GEMINI_API_KEY",
        provider="gemini",
        timeout_seconds=args.timeout,
        max_retries=2,
    )

    prompt = f"用户希望通过手势完成的操作：{args.text}"

    started = time.perf_counter()
    result = client.infer(
        prompt=prompt,
        video_path=video_path,
        screenshot_path=image_path,
        role="quick_gemini",
        prompt_version="quick",
        metadata={"input_text": args.text},
    )
    elapsed_ms = (time.perf_counter() - started) * 1000

    print("=== Gemini quick call ===")
    print(f"Model: {args.model}")
    print(f"Video: {video_path}")
    print(f"Image: {image_path}")
    print(f"Latency(ms): {elapsed_ms:.2f}")
    if result.call.error:
        print(f"Error: {result.call.error}")
    print("Response:")
    print(result.call.raw_response or "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
