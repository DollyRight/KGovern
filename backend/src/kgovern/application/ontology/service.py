from __future__ import annotations

from pathlib import Path

from kgovern.domain.modules.engine import ModuleManifest, ModuleRegistry


class OntologyService:
    def __init__(self, registry: ModuleRegistry) -> None:
        self.registry = registry

    @classmethod
    def from_directories(cls, *directories: Path) -> OntologyService:
        return cls(ModuleRegistry.from_directories(list(directories)))

    def list_modules(self) -> list[str]:
        return self.registry.module_ids()

    def register(self, manifest: ModuleManifest) -> None:
        self.registry.register(manifest)

    def json_schema(self, module_id: str, class_name: str) -> dict:
        return self.registry.generate_json_schema(module_id, class_name)
