from __future__ import annotations

import io
from typing import BinaryIO

import pytest
from pydantic import ValidationError

from kgovern.domain.models.parsing import (
    Locator,
    PageSize,
    ParsedArtifact,
    ParseMetadata,
    StructureNode,
    TextUnit,
)
from kgovern.domain.ports.parser import ParseContext, ParserRegistry
from kgovern.repositories.parsers.csv_table import CsvTableParser
from kgovern.repositories.parsers.external_tool import ExternalToolParser
from kgovern.repositories.parsers.plain_text import PlainTextParser


class _CustomSensorLogParser:
    name = "custom_sensor_log"
    version = "1.0.0"
    tier = "specialized"
    supported_media_types = ("application/x-sensor-log",)

    def supports(self, context: ParseContext) -> bool:
        return (
            context.effective_media_type == "application/x-sensor-log"
            or context.filename.endswith(".slog")
        )

    def parse(self, stream: BinaryIO, context: ParseContext) -> ParsedArtifact:
        lines = stream.read().decode("utf-8").splitlines()
        units = [
            TextUnit(
                unit_id=f"ts-{idx}",
                text=line,
                locator=Locator(kind="timeseries", timestamp=f"2026-01-01T00:00:0{idx}Z", channel="ch1"),
            )
            for idx, line in enumerate(lines)
            if line.strip()
        ]
        return ParsedArtifact(
            text_units=units,
            structures=[StructureNode(node_id="s-0", kind="series", title="ch1", unit_ids=[u.unit_id for u in units])],
            locator=Locator(kind="timeseries", channel="ch1"),
            attachments=[],
            parse_metadata=ParseMetadata(parser_name=self.name, parser_version=self.version, duration_ms=1, warnings=[]),
            encoding="utf-8",
            language="en",
            page_size=PageSize(width=0, height=0),
            unit="ms",
        )


def test_parsed_artifact_contract_rejects_missing_required_fields() -> None:
    with pytest.raises(ValidationError):
        ParsedArtifact.model_validate(
            {
                "text_units": [],
                "structures": [],
                "attachments": [],
                "encoding": "utf-8",
            }
        )


def test_same_file_parsed_by_multiple_plugins_produces_unified_contract() -> None:
    payload = b"col_a,col_b\n10,20\n30,40\n"
    ctx = ParseContext(filename="readings.csv", declared_media_type="text/csv")

    csv_artifact = CsvTableParser().parse(io.BytesIO(payload), ctx)
    txt_artifact = PlainTextParser().parse(io.BytesIO(payload), ctx)

    for artifact in (csv_artifact, txt_artifact):
        validated = ParsedArtifact.model_validate(artifact.model_dump())
        assert validated.text_units
        assert validated.structures
        assert validated.locator is not None
        assert validated.parse_metadata.parser_name
        assert validated.parse_metadata.parser_version
        assert validated.encoding
        assert validated.language
        assert validated.page_size is not None
        assert validated.unit

    assert csv_artifact.text_units[0].locator.kind == "table"
    assert csv_artifact.text_units[0].locator.row == 1
    assert txt_artifact.text_units[0].locator.kind == "code"


def test_new_format_plugin_registers_without_modifying_core_and_external_tool_uses_same_contract() -> None:
    registry = ParserRegistry()
    registry.register(PlainTextParser())
    registry.register(_CustomSensorLogParser())
    registry.register(
        ExternalToolParser(
            name="mineru",
            version="1.2.0",
            supported_media_types=("application/pdf",),
            runner=lambda data, ctx: (
                [TextUnit(unit_id="p1", text=data.decode("utf-8", errors="ignore"), locator=Locator(kind="document", page=1, paragraph=1))],
                "mineru-cli 1.2.0",
            ),
        )
    )

    slog_ctx = ParseContext(filename="capture.slog", declared_media_type="application/x-sensor-log")
    candidates = registry.resolve(slog_ctx)
    assert candidates[0].name == "custom_sensor_log"
    slog_artifact = candidates[0].parse(io.BytesIO(b"v=1.2\nv=1.5\n"), slog_ctx)
    assert slog_artifact.locator.kind == "timeseries"
    assert len(slog_artifact.text_units) == 2

    pdf_ctx = ParseContext(filename="spec.pdf", declared_media_type="application/pdf")
    pdf_candidates = registry.resolve(pdf_ctx)
    assert pdf_candidates[0].name == "mineru"
    pdf_artifact = pdf_candidates[0].parse(io.BytesIO(b"%PDF-1.7 sample"), pdf_ctx)
    assert pdf_artifact.parse_metadata.external_tool_version == "mineru-cli 1.2.0"
    assert pdf_artifact.text_units[0].locator.page == 1


def test_entry_points_discover_registered_parser_plugins() -> None:
    registry = ParserRegistry()
    loaded = registry.load_entry_points()
    assert loaded >= 2
    assert {plugin.name for plugin in registry.list_plugins()} >= {"csv_table", "plain_text"}
