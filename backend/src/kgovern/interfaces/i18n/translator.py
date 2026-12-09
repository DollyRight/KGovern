from __future__ import annotations

import json
from pathlib import Path


class Translator:
    def __init__(self, root: Path) -> None:
        self.root = root
        registry = json.loads((root / "registry.json").read_text(encoding="utf-8"))
        self.fallback = registry.get("fallback", [registry.get("default", "en-US")])

    def translate(self, key: str, locale: str | None = None) -> str:
        locales = ([locale] if locale else []) + [item for item in self.fallback if item != locale]
        for language in locales:
            path = self.root / language / "messages.json"
            if path.exists():
                value = json.loads(path.read_text(encoding="utf-8")).get(key)
                if value is not None:
                    return value
        return key
