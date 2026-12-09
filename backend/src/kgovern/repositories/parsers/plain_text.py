from __future__ import annotations

import time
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


def _decode_bytes(raw: bytes) -> tuple[str, str]:
    for encoding in ("utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8"


def _guess_language(text: str) -> str:
    return "zh" if any("\u4e00" <= char <= "\u9fff" for char in text) else "en"


class PlainTextParser:
    name: str = "plain_text"
    version: str = "1.0.0"
    tier: ParserTier = "fallback"
    supported_media_types: tuple[str, ...] = ("text/plain", "text/csv", "text/markdown", "application/json")

    def supports(self, context: ParseContext) -> bool:
        media = context.effective_media_type
        return media.startswith("text/") or media in self.supported_media_types

    def parse(self, stream: BinaryIO, context: ParseContext) -> ParsedArtifact:
        started = time.perf_counter()
        raw = stream.read()
        if b"\x00" in raw:
            raise ValueError("Binary NUL byte detected; cannot parse as plain text")
        text, encoding = _decode_bytes(raw)
        lines = text.splitlines()
        units = [
            TextUnit(
                unit_id=f"line-{index}",
                text=line,
                locator=Locator(kind="code", line=index),
            )
            for index, line in enumerate(lines, start=1)
            if line.strip()
        ]
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return ParsedArtifact(
            text_units=units,
            structures=[
                StructureNode(
                    node_id="body",
                    kind="document_lines",
                    title=context.filename,
                    unit_ids=[unit.unit_id for unit in units],
                )
            ],
            locator=Locator(kind="code", line=1 if units else 0),
            attachments=[],
            parse_metadata=ParseMetadata(
                parser_name=self.name,
                parser_version=self.version,
                duration_ms=elapsed_ms,
                warnings=list(context.warnings),
            ),
            encoding=encoding,
            language=_guess_language(text),
            page_size=PageSize(width=0, height=0),
            unit="line",
        )
