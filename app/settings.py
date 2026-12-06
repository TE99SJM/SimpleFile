"""Small JSON settings file kept in the user's app-data folder."""

from __future__ import annotations

import json
import os
from pathlib import Path

APP_DIR_NAME = "SimpleFile"


def app_data() -> Path:
    root = os.getenv("LOCALAPPDATA") if os.name == "nt" else os.getenv("XDG_DATA_HOME")
    return Path(root) / APP_DIR_NAME if root else Path.home() / ".simplefile"


class Settings:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (app_data() / "settings.json")
        self.data: dict = {}
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                self.data = loaded
        except (OSError, ValueError):
            pass

    def get(self, key: str, default=None):
        return self.data.get(key, default)

    def set(self, key: str, value) -> None:
        self.data[key] = value

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        except OSError:
            pass  # settings are a convenience; never block the app
