from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field


class ModuleError(Exception):
    """Base error for module loading and validation."""


class CyclicDependencyError(ModuleError):
    """Raised when module dependency graph contains a cycle."""


class MissingDependencyError(ModuleError):
    """Raised when a module declares a dependency that is not loaded."""


class ModuleNotFoundError(ModuleError):
    """Raised when a requested module or class does not exist."""


class FieldDefinition(BaseModel):
    name: str
    type: Literal["string", "number", "integer", "boolean", "array", "object", "date"]
    obligation: Literal["M", "C", "O"]
    enum: list[str] | None = None
    pattern: str | None = None
    ref: str | None = None
    items_ref: str | None = None
    labels: dict[str, str] = Field(default_factory=dict)


class ClassDefinition(BaseModel):
    name: str
    parent: str | None = None
    labels: dict[str, str] = Field(default_factory=dict)
    fields: list[FieldDefinition] = Field(default_factory=list)


class ModuleManifest(BaseModel):
    id: str
    version: str
    namespace: str
    depends_on: list[str] = Field(default_factory=list)
    labels: dict[str, str] = Field(default_factory=dict)
    classes: list[ClassDefinition] = Field(default_factory=list)

    def get_class(self, class_name: str) -> ClassDefinition:
        for item in self.classes:
            if item.name == class_name:
                return item
        raise ModuleNotFoundError(f"Class '{class_name}' not found in module '{self.id}'")


class ModuleRegistry:
    """Declarative module registry enforcing DAG dependencies and schema generation."""

    def __init__(self, modules: dict[str, ModuleManifest]) -> None:
        self._modules: dict[str, ModuleManifest] = {}
        for mod_id, manifest in modules.items():
            self._modules[mod_id] = manifest
        self._order = self._validate_and_sort()

    @classmethod
    def from_directories(cls, directories: list[Path]) -> ModuleRegistry:
        modules: dict[str, ModuleManifest] = {}
        for root_dir in directories:
            if not root_dir.exists():
                continue
            for yaml_file in sorted(root_dir.rglob("module.yaml")):
                raw = yaml.safe_load(yaml_file.read_text(encoding="utf-8"))
                manifest = ModuleManifest.model_validate(raw)
                if manifest.id in modules:
                    raise ModuleError(f"Duplicate module id '{manifest.id}'")
                modules[manifest.id] = manifest
        return cls(modules)

    def register(self, manifest: ModuleManifest) -> None:
        if manifest.id in self._modules:
            raise ModuleError(f"Duplicate module id '{manifest.id}'")
        candidate = {**self._modules, manifest.id: manifest}
        self._modules = candidate
        try:
            self._order = self._validate_and_sort()
        except ModuleError:
            self._modules.pop(manifest.id, None)
            raise

    def module_ids(self) -> list[str]:
        return list(self._order)

    def topological_order(self) -> list[str]:
        return list(self._order)

    def get(self, module_id: str) -> ModuleManifest:
        if module_id not in self._modules:
            raise ModuleNotFoundError(f"Module '{module_id}' not found")
        return self._modules[module_id]

    def _validate_and_sort(self) -> list[str]:
        in_degree: dict[str, int] = {mod_id: 0 for mod_id in self._modules}
        dependents: dict[str, list[str]] = {mod_id: [] for mod_id in self._modules}

        for mod_id, manifest in self._modules.items():
            if mod_id == "core" and manifest.depends_on:
                raise ModuleError("Module 'core' must not depend on any other module")
            for dep in manifest.depends_on:
                if dep not in self._modules:
                    raise MissingDependencyError(
                        f"Module '{mod_id}' depends on missing module '{dep}'"
                    )
                dependents[dep].append(mod_id)
                in_degree[mod_id] += 1

        queue = deque(sorted(mod_id for mod_id, deg in in_degree.items() if deg == 0))
        order: list[str] = []
        while queue:
            current = queue.popleft()
            order.append(current)
            for nxt in sorted(dependents[current]):
                in_degree[nxt] -= 1
                if in_degree[nxt] == 0:
                    queue.append(nxt)

        if len(order) != len(self._modules):
            unresolved = sorted(set(self._modules) - set(order))
            raise CyclicDependencyError(f"Cyclic module dependency detected: {unresolved}")

        self._validate_cross_module_refs()
        return order

    def _validate_cross_module_refs(self) -> None:
        for manifest in self._modules.values():
            allowed_targets = set(manifest.depends_on) | {manifest.id}
            for cls_def in manifest.classes:
                if cls_def.parent:
                    self._resolve_ref(cls_def.parent, manifest.id, allowed_targets)
                for field in cls_def.fields:
                    if field.ref:
                        self._resolve_ref(field.ref, manifest.id, allowed_targets)
                    if field.items_ref:
                        self._resolve_ref(field.items_ref, manifest.id, allowed_targets)

    def _resolve_ref(self, ref: str, owner_id: str, allowed_targets: set[str]) -> ClassDefinition:
        if ":" not in ref:
            raise ModuleError(f"Invalid reference '{ref}' in module '{owner_id}'")
        target_mod_id, target_cls_name = ref.split(":", 1)
        if target_mod_id not in allowed_targets:
            raise MissingDependencyError(
                f"Module '{owner_id}' references '{ref}' without declaring dependency on '{target_mod_id}'"
            )
        return self._modules[target_mod_id].get_class(target_cls_name)

    def generate_json_schema(self, module_id: str, class_name: str) -> dict[str, Any]:
        manifest = self.get(module_id)
        cls_def = manifest.get_class(class_name)
        properties: dict[str, Any] = {}
        required: list[str] = []

        for field in cls_def.fields:
            prop = self._field_to_json_schema(field)
            properties[field.name] = prop
            if field.obligation == "M":
                required.append(field.name)

        return {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": f"{manifest.namespace}{cls_def.name}",
            "title": cls_def.name,
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        }

    def _field_to_json_schema(self, field: FieldDefinition) -> dict[str, Any]:
        if field.ref:
            target_mod, target_cls = field.ref.split(":", 1)
            return self.generate_json_schema(target_mod, target_cls)
        if field.type == "array":
            schema: dict[str, Any] = {"type": "array"}
            if field.items_ref:
                target_mod, target_cls = field.items_ref.split(":", 1)
                schema["items"] = self.generate_json_schema(target_mod, target_cls)
            return schema
        if field.type == "date":
            return {"type": "string", "format": "date"}
        schema = {"type": field.type}
        if field.enum:
            schema["enum"] = list(field.enum)
        if field.pattern:
            schema["pattern"] = field.pattern
        return schema
