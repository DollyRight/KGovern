from __future__ import annotations

import time
from collections.abc import Callable
from typing import BinaryIO

from kgovern.domain.models.parsing import (
    Locator,
    PageSize,
    ParsedArtifact,
    ParseMetadata,
    ParserTier,
    StructureNode,
    TextUnit,
)
from kgovern.domain.ports.parser import ParseContext

ExternalToolRunner = Callable[[bytes, ParseContext], tuple[list[TextUnit], str]]


class ExternalToolParser:
    """Uniform adapter seam for external tools such as MinerU, pdf-inspector, or LibreOffice."""

    def __init__(
        self,
        *,
        name: str,
        version: str,
        supported_media_types: tuple[str, ...],
        runner: ExternalToolRunner,
        tier: ParserTier = "specialized",
    ) -> None:
        self.name = name
        self.version = version
        self.tier: ParserTier = tier
        self.supported_media_types = supported_media_types
        self._runner = runner

    def supports(self, context: ParseContext) -> bool:
        return context.effective_media_type in self.supported_media_types

    def parse(self, stream: BinaryIO, context: ParseContext) -> ParsedArtifact:
        started = time.perf_counter()
        units, tool_version = self._runner(stream.read(), context)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        first_locator = units[0].locator if units else Locator(kind="document", page=1)
        return ParsedArtifact(
            text_units=units,
            structures=[
                StructureNode(
                    node_id="external-doc",
                    kind="document",
                    title=context.filename,
                    unit_ids=[unit.unit_id for unit in units],
                )
            ],
            locator=first_locator,
            attachments=[],
            parse_metadata=ParseMetadata(
                parser_name=self.name,
                parser_version=self.version,
                duration_ms=elapsed_ms,
                warnings=list(context.warnings),
                external_tool_version=tool_version,
            ),
            encoding="utf-8",
            language="en",
            page_size=PageSize(width=595.0, height=842.0),
            unit="pt",
        )
