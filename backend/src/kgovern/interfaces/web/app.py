from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel

from kgovern.application.dataset.service import DatasetService
from kgovern.application.ingestion.service import IngestionService, RawDataNotFoundError
from kgovern.application.ontology.service import OntologyService
from kgovern.domain.modules.engine import ModuleError, ModuleManifest
from kgovern.repositories.blob.local_cas import LocalCasBlobStore
from kgovern.repositories.memory.raw_data_repo import InMemoryRawDataRepository


class DatasetExport(BaseModel):
    metadata: dict[str, Any]
    samples: list[dict[str, Any]] = []


class DeleteRequest(BaseModel):
    actor_id: str
    reason: str


def create_app(root: Path | None = None, blob_root: Path | None = None) -> FastAPI:
    root = root or Path(__file__).resolve().parents[5]
    ontology = OntologyService.from_directories(root / "builtins")
    ingestion = IngestionService(InMemoryRawDataRepository(), LocalCasBlobStore(blob_root or root / ".kgovern" / "blobs"))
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
    async def upload(file: UploadFile = File(), overwrite: bool = False) -> dict:
        try:
            return ingestion.upload(file.filename or "", await file.read(), overwrite=overwrite).model_dump(mode="json")
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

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

    @app.post("/api/datasets/export")
    def export_dataset(request: DatasetExport) -> dict:
        return datasets.export(request.metadata, request.samples)

    return app


app = create_app()
