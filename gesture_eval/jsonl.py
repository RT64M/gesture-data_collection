from __future__ import annotations

from pathlib import Path
from typing import Any
import json


class JsonlWriter:
    def __init__(self, path: str | Path, append: bool = False):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        mode = "a" if append else "w"
        self._handle = self.path.open(mode, encoding="utf-8")

    def write(self, item: dict[str, Any]) -> None:
        self._handle.write(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n")
        self._handle.flush()

    def close(self) -> None:
        self._handle.close()

    def __enter__(self) -> "JsonlWriter":
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()
