from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Response, UploadFile
from pydantic import BaseModel

from kgovern.application.dataset.service import DatasetService
from kgovern.application.ingestion.service import (
    IngestionService,
    RawDataNotFoundError,
    UploadSessionError,
)
from kgovern.application.ontology.management import (
    OntologyConflictError,
    OntologyManagementService,
    OntologyNotFoundError,
    ProposalStateError,
)
from kgovern.application.ontology.service import OntologyService
from kgovern.domain.models.ontology import OntologyLayout, OntologySchema
from kgovern.domain.models.raw_data import ArchiveStatus, ParseStatus
from kgovern.domain.modules.engine import ModuleError, ModuleManifest
from kgovern.domain.ontology.codec import RdfFormat
from kgovern.domain.ontology.impact import ExtractionTemplateRef, GraphFact
from kgovern.domain.ports.parser import ParserRegistry
from kgovern.repositories.blob.local_cas import LocalCasBlobStore
from kgovern.repositories.memory.ontology_repo import InMemoryOntologyRepository
from kgovern.repositories.memory.raw_data_repo import InMemoryRawDataRepository
from kgovern.repositories.parsers.csv_table import CsvTableParser
from kgovern.repositories.parsers.plain_text import PlainTextParser


class DatasetExport(BaseModel):
    metadata: dict[str, Any]
    samples: list[dict[str, Any]] = []


class DeleteRequest(BaseModel):
    actor_id: str
    reason: str


class CreateOntologyRequest(BaseModel):
    schema_data: OntologySchema
    actor_id: str
    summary: str = ""


class ImportOntologyRequest(BaseModel):
    ontology_id: str
    data: str
    fmt: RdfFormat = "turtle"
    actor_id: str
    summary: str = "imported"


class ProposalRequest(BaseModel):
    proposed_schema: OntologySchema
    actor_id: str
    reason: str
    templates: list[ExtractionTemplateRef] = []
    facts: list[GraphFact] = []


class ImpactRequest(BaseModel):
    candidate_schema: OntologySchema
    templates: list[ExtractionTemplateRef] = []
    facts: list[GraphFact] = []


class ReviewRequest(BaseModel):
    reviewer_id: str
    comment: str
    migration_plan: str | None = None


class SaveLayoutRequest(BaseModel):
    layout: OntologyLayout
    actor_id: str


class AssignOwnershipRequest(BaseModel):
    business_object_id: str
    actor_id: str
    department_id: str | None = None
    reason: str = ""


class ParseRequest(BaseModel):
    actor_id: str = "system"
    preferred_parser: str | None = None


class CorrectArtifactRequest(BaseModel):
    unit_id: str
    new_text: str
    actor_id: str
    reason: str = ""


class InitUploadRequest(BaseModel):
    filename: str
    total_size: int
    total_chunks: int
    department_id: str | None = None
    business_object_id: str | None = None
    declared_media_type: str | None = None
    uploader_id: str | None = None
    overwrite: bool = False


def _default_parser_registry() -> ParserRegistry:
    registry = ParserRegistry()
    registry.load_entry_points()
    if registry.get("plain_text") is None:
        registry.register(PlainTextParser())
    if registry.get("csv_table") is None:
        registry.register(CsvTableParser())
    return registry


def create_app(
    root: Path | None = None,
    blob_root: Path | None = None,
    parser_registry: ParserRegistry | None = None,
) -> FastAPI:
    root = root or Path(__file__).resolve().parents[5]
    ontology = OntologyService.from_directories(root / "builtins")
    ontologies = OntologyManagementService(InMemoryOntologyRepository())
    storage_base = blob_root or root / ".kgovern" / "blobs"
    ingestion = IngestionService(
        InMemoryRawDataRepository(),
        LocalCasBlobStore(storage_base),
        parser_registry=parser_registry or _default_parser_registry(),
        staging_root=storage_base.parent / "staging",
    )
    datasets = DatasetService()
    app = FastAPI()

    @app.get("/api/modules")
    def modules() -> list[str]:
        return ontology.list_modules()

    @app.post("/api/modules", status_code=201)
    def register_module(manifest: ModuleManifest) -> list[str]:
        try:
            ontology.register(manifest)
        except ModuleError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return ontology.list_modules()

    @app.get("/api/modules/{module_id}/classes/{class_name}/schema")
    def schema(module_id: str, class_name: str) -> dict:
        try:
            return ontology.json_schema(module_id, class_name)
        except ModuleError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @app.post("/api/raw-data", status_code=201)
    async def upload(
        file: UploadFile = File(),
        overwrite: bool = False,
        department_id: str | None = None,
        business_object_id: str | None = None,
        declared_media_type: str | None = None,
        uploader_id: str | None = None,
    ) -> dict:
        try:
            return ingestion.upload(
                file.filename or "",
                await file.read(),
                overwrite=overwrite,
                department_id=department_id,
                business_object_id=business_object_id,
                declared_media_type=declared_media_type,
                uploader_id=uploader_id,
            ).model_dump(mode="json")
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

    @app.get("/api/raw-data")
    def list_raw_data(
        archive_status: ArchiveStatus | None = None,
        department_id: str | None = None,
        business_object_id: str | None = None,
        parse_status: ParseStatus | None = None,
        uploader_id: str | None = None,
        include_deleted: bool = False,
    ) -> list[dict]:
        return [
            item.model_dump(mode="json")
            for item in ingestion.list_raw_data(
                archive_status=archive_status,
                department_id=department_id,
                business_object_id=business_object_id,
                parse_status=parse_status,
                uploader_id=uploader_id,
                include_deleted=include_deleted,
            )
        ]

    @app.post("/api/raw-data/uploads", status_code=201)
    def init_resumable_upload(request: InitUploadRequest) -> dict:
        try:
            return ingestion.init_resumable_upload(**request.model_dump()).model_dump(mode="json")
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

    @app.get("/api/raw-data/uploads/{session_id}")
    def get_upload_session(session_id: str) -> dict:
        try:
            return ingestion.get_upload_session(session_id).model_dump(mode="json")
        except RawDataNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error

    @app.put("/api/raw-data/uploads/{session_id}/chunks/{chunk_index}")
    async def upload_chunk(session_id: str, chunk_index: int, file: UploadFile = File()) -> dict:
        try:
            return ingestion.upload_chunk(session_id, chunk_index, await file.read()).model_dump(mode="json")
        except RawDataNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error
        except UploadSessionError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.post("/api/raw-data/uploads/{session_id}/complete", status_code=201)
    def complete_resumable_upload(session_id: str) -> dict:
        try:
            return ingestion.complete_resumable_upload(session_id).model_dump(mode="json")
        except RawDataNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error
        except UploadSessionError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/parsers")
    def list_parsers() -> list[dict]:
        return [
            {
                "name": plugin.name,
                "version": plugin.version,
                "tier": plugin.tier,
                "supported_media_types": list(plugin.supported_media_types),
            }
            for plugin in ingestion.parser_registry.list_plugins()
        ]

    @app.get("/api/raw-data/{item_id}")
    def get_raw_data(item_id: str, include_deleted: bool = False) -> dict:
        try:
            return ingestion.get(item_id, include_deleted=include_deleted).model_dump(mode="json")
        except (RawDataNotFoundError, ValueError) as error:
            raise HTTPException(status_code=404, detail="not_found") from error

    @app.post("/api/raw-data/{item_id}/verify")
    def verify_raw_data(item_id: str) -> dict:
        try:
            return {"valid": ingestion.verify_integrity(item_id)}
        except (RawDataNotFoundError, ValueError) as error:
            raise HTTPException(status_code=404, detail="not_found") from error

    @app.post("/api/raw-data/{item_id}/delete")
    def delete_raw_data(item_id: str, request: DeleteRequest) -> dict:
        try:
            return ingestion.soft_delete(item_id, actor_id=request.actor_id, reason=request.reason).model_dump(mode="json")
        except (RawDataNotFoundError, ValueError) as error:
            raise HTTPException(status_code=404, detail="not_found") from error

    @app.post("/api/raw-data/{item_id}/assign")
    def assign_raw_data(item_id: str, request: AssignOwnershipRequest) -> dict:
        try:
            return ingestion.assign_business_object(
                item_id,
                business_object_id=request.business_object_id,
                actor_id=request.actor_id,
                department_id=request.department_id,
                reason=request.reason,
            ).model_dump(mode="json")
        except RawDataNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error

    @app.get("/api/raw-data/{item_id}/ownership-history")
    def raw_data_ownership_history(item_id: str) -> list[dict]:
        try:
            return [item.model_dump(mode="json") for item in ingestion.ownership_history(item_id)]
        except RawDataNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error

    @app.post("/api/raw-data/{item_id}/parse")
    def parse_raw_data(item_id: str, request: ParseRequest) -> dict:
        try:
            return ingestion.parse_raw_data(
                item_id, actor_id=request.actor_id, preferred_parser=request.preferred_parser
            ).model_dump(mode="json")
        except RawDataNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error

    @app.get("/api/raw-data/{item_id}/artifacts")
    def list_raw_data_artifacts(item_id: str) -> list[dict]:
        try:
            return [item.model_dump(mode="json") for item in ingestion.list_artifact_versions(item_id)]
        except RawDataNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error

    @app.post("/api/raw-data/{item_id}/artifacts/correct", status_code=201)
    def correct_raw_data_artifact(item_id: str, request: CorrectArtifactRequest) -> dict:
        try:
            return ingestion.correct_artifact(
                item_id,
                unit_id=request.unit_id,
                new_text=request.new_text,
                actor_id=request.actor_id,
                reason=request.reason,
            ).model_dump(mode="json")
        except RawDataNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error
        except (ValueError, KeyError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.post("/api/datasets/export")
    def export_dataset(request: DatasetExport) -> dict:
        return datasets.export(request.metadata, request.samples)

    @app.get("/api/ontologies")
    def list_ontologies(include_deleted: bool = False) -> list[dict]:
        return [item.model_dump(mode="json") for item in ontologies.list_ontologies(include_deleted=include_deleted)]

    @app.post("/api/ontologies", status_code=201)
    def create_ontology(request: CreateOntologyRequest) -> dict:
        try:
            return ontologies.create_ontology(
                request.schema_data, actor_id=request.actor_id, summary=request.summary
            ).model_dump(mode="json")
        except OntologyConflictError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

    @app.post("/api/ontologies/import", status_code=201)
    def import_ontology(request: ImportOntologyRequest) -> dict:
        try:
            return ontologies.import_ontology(
                request.ontology_id,
                request.data,
                fmt=request.fmt,
                actor_id=request.actor_id,
                summary=request.summary,
            ).model_dump(mode="json")
        except OntologyConflictError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except Exception as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/ontologies/{ontology_id}")
    def get_ontology(ontology_id: str, version: str | None = None, include_deleted: bool = False) -> dict:
        try:
            return ontologies.get_version(
                ontology_id, version=version, include_deleted=include_deleted
            ).model_dump(mode="json")
        except OntologyNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error

    @app.post("/api/ontologies/{ontology_id}/delete")
    def delete_ontology(ontology_id: str, request: DeleteRequest) -> dict:
        try:
            return ontologies.delete_ontology(
                ontology_id, actor_id=request.actor_id, reason=request.reason
            ).model_dump(mode="json")
        except OntologyNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error

    @app.get("/api/ontologies/{ontology_id}/versions")
    def list_ontology_versions(ontology_id: str, include_deleted: bool = False) -> list[dict]:
        try:
            return [
                item.model_dump(mode="json")
                for item in ontologies.list_versions(ontology_id, include_deleted=include_deleted)
            ]
        except OntologyNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error

    @app.get("/api/ontologies/{ontology_id}/diff")
    def diff_ontology(ontology_id: str, from_version: str, to_version: str) -> dict:
        try:
            return ontologies.compare_versions(ontology_id, from_version, to_version).model_dump(mode="json")
        except OntologyNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error

    @app.post("/api/ontologies/{ontology_id}/impact")
    def impact_ontology(ontology_id: str, request: ImpactRequest) -> dict:
        try:
            return ontologies.analyze_change_impact(
                ontology_id,
                request.candidate_schema,
                templates=request.templates,
                facts=request.facts,
            ).model_dump(mode="json")
        except OntologyNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error

    @app.post("/api/ontologies/{ontology_id}/proposals", status_code=201)
    def submit_ontology_proposal(ontology_id: str, request: ProposalRequest) -> dict:
        try:
            return ontologies.submit_proposal(
                ontology_id,
                request.proposed_schema,
                actor_id=request.actor_id,
                reason=request.reason,
                templates=request.templates,
                facts=request.facts,
            ).model_dump(mode="json")
        except OntologyNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/ontologies/{ontology_id}/proposals")
    def list_ontology_proposals(ontology_id: str) -> list[dict]:
        return [item.model_dump(mode="json") for item in ontologies.list_proposals(ontology_id)]

    @app.post("/api/ontologies/proposals/{proposal_id}/approve")
    def approve_ontology_proposal(proposal_id: str, request: ReviewRequest) -> dict:
        try:
            return ontologies.approve_proposal(
                proposal_id,
                reviewer_id=request.reviewer_id,
                comment=request.comment,
                migration_plan=request.migration_plan,
            ).model_dump(mode="json")
        except OntologyNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error
        except ProposalStateError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.post("/api/ontologies/proposals/{proposal_id}/reject")
    def reject_ontology_proposal(proposal_id: str, request: ReviewRequest) -> dict:
        try:
            return ontologies.reject_proposal(
                proposal_id,
                reviewer_id=request.reviewer_id,
                comment=request.comment,
            ).model_dump(mode="json")
        except OntologyNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error
        except ProposalStateError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/ontologies/{ontology_id}/layout")
    def get_ontology_layout(ontology_id: str) -> dict:
        try:
            return ontologies.get_layout(ontology_id).model_dump(mode="json")
        except OntologyNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error

    @app.put("/api/ontologies/{ontology_id}/layout")
    def save_ontology_layout(ontology_id: str, request: SaveLayoutRequest) -> dict:
        try:
            return ontologies.save_layout(
                ontology_id, request.layout, actor_id=request.actor_id
            ).model_dump(mode="json")
        except OntologyNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error

    @app.get("/api/ontologies/{ontology_id}/export")
    def export_ontology(
        ontology_id: str,
        fmt: str = "turtle",
        version: str | None = None,
    ) -> Response:
        try:
            if fmt in ("turtle", "xml", "json-ld"):
                media = {
                    "turtle": "text/turtle",
                    "xml": "application/rdf+xml",
                    "json-ld": "application/ld+json",
                }[fmt]
                return Response(
                    content=ontologies.export_version(ontology_id, version=version, fmt=fmt),  # type: ignore[arg-type]
                    media_type=media,
                )
            if fmt == "svg":
                return Response(content=ontologies.export_svg(ontology_id, version=version), media_type="image/svg+xml")
            if fmt == "png":
                return Response(content=ontologies.export_png(ontology_id, version=version), media_type="image/png")
            if fmt == "csv":
                return Response(content=ontologies.export_csv(ontology_id, version=version), media_type="text/csv")
            raise HTTPException(status_code=400, detail="unsupported_format")
        except OntologyNotFoundError as error:
            raise HTTPException(status_code=404, detail="not_found") from error

    return app


app = create_app()
