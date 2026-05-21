from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol
import base64
import hashlib
import json
import os
import random
import re
import textwrap
import time
import uuid

import requests

from gesture_eval.api_keys import api_key_config_error
from gesture_eval.env import ensure_env_loaded, read_env_file
from gesture_eval.providers import SHARED_API_KEY_ENV, api_key_env_candidates_for_provider


SCREENSHOT_WORKFLOW_VERSION = "screenshot-workflow-v1"
DEFAULT_IMAGE_MODEL = "gpt-image-2"
DEFAULT_PROMPT_MODEL = "deepseek-v4-pro"
DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_OPENAI_COMPAT_BASE_URL_ENV = "OPENAI_BASE_URL"
DEFAULT_DEEPSEEK_BASE_URL_ENV = "DEEPSEEK_BASE_URL"
DEFAULT_DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEFAULT_NOISE_LIBRARY = [
    {
        "noise_id": "popup_notification",
        "label": "small pop-up notification",
        "instruction": "include one small non-blocking pop-up notification near an edge",
    },
    {
        "noise_id": "status_bar",
        "label": "busy status bar",
        "instruction": "show realistic status bars, tabs, or browser chrome without obscuring the target",
    },
    {
        "noise_id": "wallpaper_visible",
        "label": "visible desktop wallpaper",
        "instruction": "let a desktop wallpaper or background show behind one app window",
    },
    {
        "noise_id": "already_open_page",
        "label": "already-open page state",
        "instruction": "make the interface look like an already-open, mid-task page rather than a blank start screen",
    },
    {
        "noise_id": "small_window",
        "label": "small window",
        "instruction": "render the main app in a smaller foreground window with surrounding desktop context",
    },
    {
        "noise_id": "split_screen",
        "label": "split-screen multitasking",
        "instruction": "use a split-screen layout with a secondary app visible beside the primary target",
    },
]


@dataclass(frozen=True)
class ScreenshotRequest:
    sample_id: str
    ui_categories: list[str]
    person_categories: list[str]
    config: dict[str, Any]


@dataclass(frozen=True)
class ScreenshotResult:
    screenshot_path: Path
    screen_source: str
    screen_generator_version: str | None
    metadata: dict[str, Any]


@dataclass(frozen=True)
class PromptDraft:
    prompt: str
    provider: str
    model: str
    raw_response: str | None = None


@dataclass(frozen=True)
class GeneratedScreenshot:
    screenshot_path: Path
    prompt_path: Path
    manifest_path: Path
    metadata: dict[str, Any]


@dataclass(frozen=True)
class ScreenshotWorkflowConfig:
    output_dir: Path
    count: int = 1
    image_model: str = DEFAULT_IMAGE_MODEL
    image_size: str = "1536x1024"
    image_quality: str = "medium"
    image_base_url: str = DEFAULT_OPENAI_BASE_URL
    image_api_key_env: str = SHARED_API_KEY_ENV
    prompt_provider: str = "deepseek"
    prompt_model: str = DEFAULT_PROMPT_MODEL
    prompt_base_url: str = DEFAULT_DEEPSEEK_BASE_URL
    prompt_api_key_env: str = SHARED_API_KEY_ENV
    use_prompt_model: bool = False
    system_os: str = "windows"
    seed: int | None = None
    noise_count: int = 1
    timeout_seconds: float = 120
    max_retries: int = 2


class ScreenshotProvider(Protocol):
    def create(self, request: ScreenshotRequest) -> ScreenshotResult:
        """Create or locate a screenshot for a future screenshot test machine."""


class StaticScreenshotProvider:
    """Provider that returns already-authored screenshot paths."""

    def create(self, request: ScreenshotRequest) -> ScreenshotResult:
        path_value = request.config.get("screenshot_path")
        if not isinstance(path_value, str):
            raise ValueError("StaticScreenshotProvider requires config.screenshot_path")
        path = Path(path_value).resolve()
        if not path.is_file():
            raise FileNotFoundError(path)
        return ScreenshotResult(
            screenshot_path=path,
            screen_source="static_fixture",
            screen_generator_version=None,
            metadata={"sample_id": request.sample_id},
        )


class ScreenshotGenerationWorkflow:
    def __init__(
        self,
        config: ScreenshotWorkflowConfig,
        *,
        prompt_client: Any | None = None,
        image_client: Any | None = None,
        rng: random.Random | None = None,
    ):
        self.config = config
        self.prompt_client = prompt_client or OpenAICompatibleTextClient(
            provider=config.prompt_provider,
            model=config.prompt_model,
            base_url=config.prompt_base_url,
            api_key_env=config.prompt_api_key_env,
            timeout_seconds=config.timeout_seconds,
            max_retries=config.max_retries,
        )
        self.image_client = image_client or OpenAIImageClient(
            model=config.image_model,
            base_url=config.image_base_url,
            api_key_env=config.image_api_key_env,
            size=config.image_size,
            quality=config.image_quality,
            timeout_seconds=config.timeout_seconds,
            max_retries=config.max_retries,
        )
        self.rng = rng or random.Random(config.seed)

    def generate(self, *, core_intent: str, ui_categories: list[str] | None = None, person_categories: list[str] | None = None) -> list[GeneratedScreenshot]:
        if not core_intent.strip():
            raise ValueError("core_intent is required")
        self.config.output_dir.mkdir(parents=True, exist_ok=True)
        results = []
        for index in range(self.config.count):
            sample_id = _sample_id(core_intent, index)
            noise_items = self._select_noise()
            initial_prompt = build_initial_prompt(
                core_intent=core_intent,
                ui_categories=ui_categories or [],
                person_categories=person_categories or [],
                system_os=self.config.system_os,
                noise_items=noise_items,
            )
            if self.config.use_prompt_model:
                prompt_draft = self.prompt_client.generate(initial_prompt)
            else:
                prompt_draft = PromptDraft(prompt=initial_prompt, provider="local", model="template")
            screenshot_path = self.config.output_dir / f"{sample_id}.png"
            image_metadata = self.image_client.generate(prompt_draft.prompt, screenshot_path)
            metadata = {
                "workflow_version": SCREENSHOT_WORKFLOW_VERSION,
                "sample_id": sample_id,
                "core_intent": core_intent.strip(),
                "ui_categories": ui_categories or [],
                "person_categories": person_categories or [],
                "system_os": self.config.system_os,
                "noise": noise_items,
                "initial_prompt": initial_prompt,
                "prompt": prompt_draft.prompt,
                "prompt_provider": prompt_draft.provider,
                "prompt_model": prompt_draft.model,
                "image_provider": "gpt",
                "image_model": self.config.image_model,
                "image_size": self.config.image_size,
                "image_quality": self.config.image_quality,
                "screen_source": "ai_generated",
                "screen_generator_version": "gpt_image",
                "created_at": _iso_now(),
                "image_metadata": image_metadata,
            }
            prompt_path = screenshot_path.with_suffix(".prompt.txt")
            manifest_path = screenshot_path.with_suffix(".json")
            prompt_path.write_text(prompt_draft.prompt, encoding="utf-8")
            manifest_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
            results.append(GeneratedScreenshot(screenshot_path=screenshot_path, prompt_path=prompt_path, manifest_path=manifest_path, metadata=metadata))
        return results

    def _select_noise(self) -> list[dict[str, str]]:
        count = max(0, min(self.config.noise_count, len(DEFAULT_NOISE_LIBRARY)))
        if count == 0:
            return []
        return [dict(item) for item in self.rng.sample(DEFAULT_NOISE_LIBRARY, count)]


class WorkflowScreenshotProvider:
    """ScreenshotProvider adapter for the automated GPT screenshot workflow."""

    def __init__(self, workflow: ScreenshotGenerationWorkflow):
        self.workflow = workflow

    def create(self, request: ScreenshotRequest) -> ScreenshotResult:
        core_intent = str(request.config.get("core_intent") or request.config.get("intent") or "").strip()
        if not core_intent:
            raise ValueError("WorkflowScreenshotProvider requires config.core_intent")
        results = self.workflow.generate(
            core_intent=core_intent,
            ui_categories=request.ui_categories,
            person_categories=request.person_categories,
        )
        if not results:
            raise RuntimeError("screenshot workflow produced no result")
        result = results[0]
        return ScreenshotResult(
            screenshot_path=result.screenshot_path,
            screen_source="ai_generated",
            screen_generator_version="gpt_image",
            metadata={**result.metadata, "request_sample_id": request.sample_id},
        )


class OpenAICompatibleTextClient:
    def __init__(
        self,
        *,
        provider: str,
        model: str,
        base_url: str,
        api_key_env: str = SHARED_API_KEY_ENV,
        timeout_seconds: float = 120,
        max_retries: int = 2,
    ):
        self.provider = provider
        self.model = model
        self.base_url = _normalize_base_url(base_url)
        self.api_key_env = api_key_env
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    def generate(self, initial_prompt: str) -> PromptDraft:
        ensure_env_loaded()
        api_key = _api_key_from_env(self.api_key_env, self.provider)
        if not api_key:
            raise RuntimeError(f"missing API key env var: {self.api_key_env}")
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": "You write concise image-generation prompts for realistic UI screenshots used in HCI gesture studies. Return only the final prompt.",
                },
                {"role": "user", "content": initial_prompt},
            ],
        }
        response = _request_json_with_retries(
            "POST",
            _api_url(self.base_url, "chat/completions"),
            payload=payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout_seconds=self.timeout_seconds,
            max_retries=self.max_retries,
        )
        parsed = response.json()
        prompt = str(parsed["choices"][0]["message"]["content"]).strip()
        return PromptDraft(prompt=prompt, provider=self.provider, model=self.model, raw_response=response.text)


class OpenAIImageClient:
    def __init__(
        self,
        *,
        model: str = DEFAULT_IMAGE_MODEL,
        base_url: str = DEFAULT_OPENAI_BASE_URL,
        api_key_env: str = SHARED_API_KEY_ENV,
        size: str = "1536x1024",
        quality: str = "medium",
        timeout_seconds: float = 120,
        max_retries: int = 2,
    ):
        self.model = model
        self.base_url = _normalize_base_url(base_url)
        self.api_key_env = api_key_env
        self.size = size
        self.quality = quality
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    def generate(self, prompt: str, output_path: Path) -> dict[str, Any]:
        ensure_env_loaded()
        api_key = _api_key_from_env(self.api_key_env, "gpt")
        if not api_key:
            raise RuntimeError(f"missing API key env var: {self.api_key_env}")
        payload = {
            "model": self.model,
            "prompt": prompt,
            "size": self.size,
            "quality": self.quality,
            "n": 1,
        }
        response = _request_json_with_retries(
            "POST",
            _api_url(self.base_url, "images/generations"),
            payload=payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout_seconds=self.timeout_seconds,
            max_retries=self.max_retries,
        )
        parsed = response.json()
        item = _first_image_item(parsed)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        if "b64_json" in item:
            output_path.write_bytes(base64.b64decode(str(item["b64_json"])))
        elif "url" in item:
            _download_image(str(item["url"]), output_path, timeout_seconds=self.timeout_seconds, max_retries=self.max_retries)
        else:
            raise RuntimeError("image response did not contain b64_json or url")
        return {
            "response_id": parsed.get("id"),
            "revised_prompt": item.get("revised_prompt"),
            "output_bytes": output_path.stat().st_size,
        }


class MockImageClient:
    def __init__(self, *, model: str = "mock-gpt-image"):
        self.model = model

    def generate(self, prompt: str, output_path: Path) -> dict[str, Any]:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(_mock_png_bytes(prompt))
        return {"response_id": "mock-image", "revised_prompt": prompt, "output_bytes": output_path.stat().st_size}


class MockPromptClient:
    def __init__(self, *, model: str = "mock-prompt"):
        self.provider = "mock"
        self.model = model

    def generate(self, initial_prompt: str) -> PromptDraft:
        return PromptDraft(
            prompt=f"{initial_prompt}\n\nKeep all interface text short and generic; make the screenshot plausible and uncluttered.",
            provider=self.provider,
            model=self.model,
            raw_response=None,
        )


def build_initial_prompt(
    *,
    core_intent: str,
    ui_categories: list[str],
    person_categories: list[str],
    system_os: str,
    noise_items: list[dict[str, str]],
) -> str:
    categories = ", ".join([*ui_categories, *person_categories]) or "general productivity UI"
    noise_text = "; ".join(item["instruction"] for item in noise_items) or "no additional visual noise"
    platform = _platform_prompt(system_os)
    return textwrap.dedent(
        f"""
        Generate one photorealistic desktop computer screenshot for an HCI gesture-intent dataset.

        Core user intent to make possible: {core_intent.strip()}
        Platform style: {platform}
        Interface category hints: {categories}
        Random visual noise to include: {noise_text}

        Composition:
        - Make the screen feel like a real user workstation captured mid-task, not a clean UI mockup.
        - The primary focus should be a browser window showing a clear web page or web app where the core intent can be performed.
        - Add natural overlapping desktop windows when appropriate, such as VS Code, a terminal, Finder/File Explorer, notes, calendar, or downloads.
        - Keep development tools as secondary context in a corner or side area; they should not steal focus from the web page.
        - Preserve operating-system chrome such as the menu bar, Dock, taskbar, window controls, browser tabs, address bar, bookmarks bar, shadows, and desktop wallpaper.
        - Use realistic window proportions, mild overlap, readable but generic UI text, and a 16:10 or 16:9 screenshot-like framing.

        Requirements:
        - Show the actual interface state that would let a participant perform the core intent.
        - Use a natural desktop or web-app screenshot composition, not an illustration, poster, phone mockup, isolated app frame, or marketing hero.
        - Include enough surrounding UI context for a vision-language model to infer the operation target.
        - Keep the target visible and unambiguous even with the added noise.
        - Avoid watermarks, camera views, hands, cursors, gesture arrows, annotations, bounding boxes, and labels that reveal the answer.
        - Do not include private data, real brand credentials, copyrighted characters, or readable personal information.
        """
    ).strip()


def _platform_prompt(system_os: str) -> str:
    normalized = system_os.strip().lower()
    if normalized in {"mac", "macos", "osx", "darwin"}:
        return "macOS desktop with top menu bar, traffic-light window controls, Dock, Chrome/Safari-style browser chrome, and realistic wallpaper"
    if normalized in {"win", "windows"}:
        return "Windows desktop with taskbar, system tray, File Explorer/Edge/Chrome-style browser chrome, and realistic wallpaper"
    if normalized in {"linux", "ubuntu"}:
        return "Linux desktop with top bar or dock, terminal/dev-tool windows, browser chrome, and realistic wallpaper"
    return system_os.strip() or "Windows desktop with taskbar, browser chrome, and realistic wallpaper"


def _sample_id(core_intent: str, index: int) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", core_intent.lower()).strip("-")[:42] or "screenshot"
    digest = hashlib.sha1(f"{core_intent}:{index}:{uuid.uuid4()}".encode("utf-8")).hexdigest()[:8]
    return f"{slug}-{digest}"


def _api_key_from_env(api_key_env: str, provider: str) -> str:
    ensure_env_loaded()
    for env_key in api_key_env_candidates_for_provider(provider, preferred_env=api_key_env or SHARED_API_KEY_ENV):
        value = os.environ.get(env_key, "").strip()
        config_error = api_key_config_error(env_key, value)
        if config_error:
            raise RuntimeError(config_error)
        if value:
            return value
    return ""


def env_default(name: str, fallback: str) -> str:
    ensure_env_loaded()
    value = os.environ.get(name, "").strip() or read_env_file().get(name, "").strip()
    return value or fallback


def _normalize_base_url(base_url: str) -> str:
    return base_url.rstrip("/")


def _api_url(base_url: str, endpoint: str) -> str:
    normalized = _normalize_base_url(base_url)
    if normalized.endswith("/v1"):
        return f"{normalized}/{endpoint.lstrip('/')}"
    return f"{normalized}/v1/{endpoint.lstrip('/')}"


def _first_image_item(payload: dict[str, Any]) -> dict[str, Any]:
    data = payload.get("data")
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        raise RuntimeError("image response did not contain data[0]")
    return data[0]


def _request_json_with_retries(
    method: str,
    url: str,
    *,
    payload: dict[str, Any],
    headers: dict[str, str],
    timeout_seconds: float,
    max_retries: int,
) -> requests.Response:
    attempt = 0
    while True:
        try:
            response = requests.request(method, url, json=payload, headers=headers, timeout=timeout_seconds)
            if response.status_code >= 500 and attempt < max_retries:
                time.sleep(2**attempt)
                attempt += 1
                continue
            response.raise_for_status()
            return response
        except (requests.Timeout, requests.ConnectionError) as exc:
            if attempt >= max_retries:
                raise RuntimeError(f"{type(exc).__name__}: {exc}") from exc
            time.sleep(2**attempt)
            attempt += 1


def _download_image(url: str, output_path: Path, *, timeout_seconds: float, max_retries: int) -> None:
    attempt = 0
    while True:
        try:
            response = requests.get(url, timeout=timeout_seconds)
            if response.status_code >= 500 and attempt < max_retries:
                time.sleep(2**attempt)
                attempt += 1
                continue
            response.raise_for_status()
            output_path.write_bytes(response.content)
            return
        except (requests.Timeout, requests.ConnectionError) as exc:
            if attempt >= max_retries:
                raise RuntimeError(f"{type(exc).__name__}: {exc}") from exc
            time.sleep(2**attempt)
            attempt += 1


def _mock_png_bytes(prompt: str) -> bytes:
    # Deterministic 1x1 PNG; prompt affects ancillary-free color for easy smoke checks.
    color = hashlib.sha1(prompt.encode("utf-8")).digest()[:3]
    import struct
    import zlib

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    raw_scanline = b"\x00" + color
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw_scanline)) + chunk(b"IEND", b"")


def _iso_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
