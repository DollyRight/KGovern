from __future__ import annotations

import csv
import io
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
from kgovern.repositories.parsers.plain_text import _decode_bytes, _guess_language


class CsvTableParser:
    name: str = "csv_table"
    version: str = "1.0.0"
    tier: ParserTier = "specialized"
    supported_media_types: tuple[str, ...] = ("text/csv",)

    def supports(self, context: ParseContext) -> bool:
        return context.effective_media_type == "text/csv" or context.filename.lower().endswith(".csv")

    def parse(self, stream: BinaryIO, context: ParseContext) -> ParsedArtifact:
        started = time.perf_counter()
        raw = stream.read()
        if b"\x00" in raw:
            raise ValueError("Binary NUL byte detected; invalid CSV")
        text, encoding = _decode_bytes(raw)
        sample = text[:2048]
        delimiter = ","
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
        except csv.Error:
            delimiter = ","
        rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
        if not rows:
            raise ValueError("Empty CSV file")
        headers = [col.strip() or f"col_{idx}" for idx, col in enumerate(rows[0])]
        units: list[TextUnit] = []
        for row_idx, values in enumerate(rows[1:], start=1):
            for col_idx, cell_val in enumerate(values):
                col_name = headers[col_idx] if col_idx < len(headers) else f"col_{col_idx}"
                units.append(
                    TextUnit(
                        unit_id=f"r{row_idx}_c{col_idx}",
                        text=cell_val,
                        locator=Locator(kind="table", row=row_idx, column=col_name),
                    )
                )
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return ParsedArtifact(
            text_units=units,
            structures=[
                StructureNode(
                    node_id="table-0",
                    kind="table",
                    title=context.filename,
                    unit_ids=[unit.unit_id for unit in units],
                )
            ],
            locator=Locator(kind="table", row=1 if rows[1:] else 0, column=headers[0] if headers else None),
            attachments=[],
            parse_metadata=ParseMetadata(
                parser_name=self.name,
                parser_version=self.version,
                duration_ms=elapsed_ms,
                warnings=list(context.warnings),
            ),
            encoding=encoding,
            language=_guess_language(text),
            page_size=PageSize(width=float(len(headers)), height=float(max(0, len(rows) - 1))),
            unit="cell",
        )
