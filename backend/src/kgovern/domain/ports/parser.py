from __future__ import annotations

from importlib.metadata import entry_points
from typing import BinaryIO, Protocol

from pydantic import BaseModel, Field

from kgovern.domain.models.parsing import ParsedArtifact, ParserTier

_TIER_ORDER: dict[ParserTier, int] = {"specialized": 0, "generic": 1, "fallback": 2}


class ParseContext(BaseModel):
    filename: str
    declared_media_type: str | None = None
    sniffed_media_type: str | None = None
    extension_media_type: str | None = None
    warnings: list[str] = Field(default_factory=list)

    @property
    def effective_media_type(self) -> str:
        return (
            self.declared_media_type
            or self.sniffed_media_type
            or self.extension_media_type
            or "application/octet-stream"
        )


class ParserPlugin(Protocol):
    name: str
    version: str
    tier: ParserTier
    supported_media_types: tuple[str, ...]

    def supports(self, context: ParseContext) -> bool: ...
    def parse(self, stream: BinaryIO, context: ParseContext) -> ParsedArtifact: ...


class ParserRegistry:
    """Format-agnostic plugin registry ordered by fallback tier."""

    def __init__(self) -> None:
        self._plugins: dict[str, ParserPlugin] = {}

    def register(self, plugin: ParserPlugin) -> None:
        self._plugins[plugin.name] = plugin

    def unregister(self, name: str) -> None:
        self._plugins.pop(name, None)

    def get(self, name: str) -> ParserPlugin | None:
        return self._plugins.get(name)

    def list_plugins(self) -> list[ParserPlugin]:
        return sorted(self._plugins.values(), key=lambda item: (_TIER_ORDER[item.tier], item.name))

    def resolve(self, context: ParseContext, *, preferred_parser: str | None = None) -> list[ParserPlugin]:
        if preferred_parser:
            chosen = self._plugins.get(preferred_parser)
            return [chosen] if chosen is not None else []
        matching = [plugin for plugin in self._plugins.values() if plugin.supports(context)]
        return sorted(matching, key=lambda item: (_TIER_ORDER[item.tier], item.name))

    def load_entry_points(self, group: str = "kgovern.parsers") -> int:
        loaded = 0
        for ep in entry_points(group=group):
            factory = ep.load()
            plugin = factory() if callable(factory) else factory
            self.register(plugin)
            loaded += 1
        return loaded
