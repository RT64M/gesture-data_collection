"""Check that tracked files are safe for a public repository."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

BLOCKED_PREFIXES = (
    "data/",
    "runs/",
    "output/",
    "pic/",
    ".tmp-tests/",
    ".superpowers/",
    ".playwright-cli/",
    ".uv-cache/",
    ".venv/",
    "archive/",
    "docs/superpowers/",
    "gesture_eval/web/static/app/assets/",
)

BLOCKED_EXACT = {
    ".env",
    "AGENTS.md",
    "ARCHITECTURE.md",
    "FIX_PLAN.md",
    "HUMAN.md",
    "INTERFACE.md",
    "NICKNAME.md",
    "TODO.md",
    "plan.md",
    "docs/deployment_google_cloud_vm.md",
    "gesture_eval/web/static/app/index.html",
}

BLOCKED_SUFFIXES = (
    ".sqlite",
    ".sqlite-shm",
    ".sqlite-wal",
    ".tsbuildinfo",
)

ALLOWED_MEDIA_PREFIXES = (
    "examples/media/videos/",
    "examples/media/screenshots/",
    "docs/images/",
)

SECRET_ASSIGNMENT = re.compile(
    r"(?im)^(?:export\s+)?[A-Z0-9_]*(?:API_KEY|TOKEN|SECRET|PASSWORD)\s*=\s*(?!\s*(?:$|<|example|changeme|your-|dummy|test))(.+)$"
)
SECRET_INLINE = re.compile(
    r"(?i)\b(?:sk-[A-Za-z0-9_-]{20,}|sk-or-v1-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{20,})\b"
)


def git_ls_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files"],
        cwd=ROOT,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
    )
    return [line for line in result.stdout.splitlines() if line]


def is_text_file(path: Path) -> bool:
    try:
        data = path.read_bytes()[:4096]
    except OSError:
        return False
    return b"\0" not in data


def blocked_path_reason(relpath: str) -> str | None:
    if relpath in BLOCKED_EXACT:
        return "private/development file must not be tracked"
    if any(relpath.startswith(prefix) for prefix in BLOCKED_PREFIXES):
        return "private/generated directory must not be tracked"
    if relpath.endswith(BLOCKED_SUFFIXES):
        return "generated database/build artifact must not be tracked"
    if relpath.endswith(".webm"):
        return "real collected WebM videos must not be tracked"
    if relpath.lower().endswith((".mp4", ".mov", ".mkv", ".avi")) and not relpath.startswith(
        ALLOWED_MEDIA_PREFIXES
    ):
        return "video files outside public examples must not be tracked"
    return None


def scan_secret_text(relpath: str) -> str | None:
    path = ROOT / relpath
    if not path.is_file() or not is_text_file(path):
        return None
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    if SECRET_INLINE.search(text):
        return "looks like a real API key token"
    if relpath != ".env.example" and SECRET_ASSIGNMENT.search(text):
        return "contains a non-empty secret-like assignment"
    return None


def main() -> int:
    failures: list[str] = []
    for relpath in git_ls_files():
        reason = blocked_path_reason(relpath) or scan_secret_text(relpath)
        if reason:
            failures.append(f"{relpath}: {reason}")

    if failures:
        print("Public release check failed:", file=sys.stderr)
        for failure in failures:
            print(f"- {failure}", file=sys.stderr)
        return 1

    print("Public release check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
