from __future__ import annotations

from pathlib import Path

import pytest

from kgovern.domain.modules.engine import CyclicDependencyError, ModuleRegistry

REPO_ROOT = Path(__file__).resolve().parents[3]
BUILTINS_DIR = REPO_ROOT / "builtins"
EXAMPLES_DIR = REPO_ROOT / "modules" / "_examples"


def test_loads_three_builtin_modules_and_verifies_dag() -> None:
    registry = ModuleRegistry.from_directories([BUILTINS_DIR])
    assert set(registry.module_ids()) == {"core", "annotation", "metadata"}

    core_mod = registry.get("core")
    annotation_mod = registry.get("annotation")
    metadata_mod = registry.get("metadata")

    assert core_mod.depends_on == []
    assert annotation_mod.depends_on == ["core"]
    assert set(metadata_mod.depends_on) == {"core", "annotation"}

    load_order = registry.topological_order()
    assert load_order.index("core") < load_order.index("annotation")
    assert load_order.index("annotation") < load_order.index("metadata")


def test_builtin_metadata_and_annotation_match_gb48563_fields() -> None:
    registry = ModuleRegistry.from_directories([BUILTINS_DIR])
    metadata_mod = registry.get("metadata")
    annotation_mod = registry.get("annotation")

    dataset_cls = metadata_mod.get_class("DatasetMetadata")
    expected_dataset_fields = {
        "id": "C",
        "name": "M",
        "hash_value": "M",
        "type": "M",
        "modality": "M",
        "language": "O",
        "technology": "M",
        "task": "M",
        "phase": "M",
        "storage_footprint": "M",
        "sample_number": "M",
        "release_time": "M",
        "last_modified_time": "M",
        "version": "M",
        "license": "M",
        "quality_information": "M",
        "description": "O",
    }
    assert len(dataset_cls.fields) == 17
    assert {field.name: field.obligation for field in dataset_cls.fields} == expected_dataset_fields

    sample_cls = metadata_mod.get_class("SampleMetadata")
    expected_sample_fields = {
        "sample_id": "M",
        "sample_content": "M",
        "annotation_information": "C",
        "original_time": "M",
        "last_modified_time": "M",
        "source_type": "M",
        "source_details": "M",
        "generated_data_indicator": "M",
    }
    assert len(sample_cls.fields) == 8
    assert {field.name: field.obligation for field in sample_cls.fields} == expected_sample_fields

    ann_field = next(f for f in sample_cls.fields if f.name == "annotation_information")
    assert ann_field.ref == "annotation:AnnotationInformation"

    ann_cls = annotation_mod.get_class("AnnotationInformation")
    expected_ann_fields = {
        "label": "C",
        "annotation_mode": "C",
        "annotation_tool": "C",
        "annotator_type": "C",
    }
    assert len(ann_cls.fields) == 4
    assert {field.name: field.obligation for field in ann_cls.fields} == expected_ann_fields


def test_rejects_cyclic_module_dependencies(tmp_path: Path) -> None:
    mod_a = tmp_path / "mod_a"
    mod_b = tmp_path / "mod_b"
    mod_a.mkdir()
    mod_b.mkdir()
    (mod_a / "module.yaml").write_text(
        'id: mod_a\nversion: 1.0.0\nnamespace: "urn:kgovern:schema:mod_a:"\ndepends_on: [mod_b]\nclasses: []\n',
        encoding="utf-8",
    )
    (mod_b / "module.yaml").write_text(
        'id: mod_b\nversion: 1.0.0\nnamespace: "urn:kgovern:schema:mod_b:"\ndepends_on: [mod_a]\nclasses: []\n',
        encoding="utf-8",
    )
    with pytest.raises(CyclicDependencyError):
        ModuleRegistry.from_directories([BUILTINS_DIR, tmp_path])


def test_loads_minimal_user_module_without_core_changes_and_generates_json_schema() -> None:
    registry = ModuleRegistry.from_directories([BUILTINS_DIR, EXAMPLES_DIR])
    assert "minimal_user_module" in registry.module_ids()

    schema = registry.generate_json_schema("minimal_user_module", "CustomArtifact")
    assert schema["type"] == "object"
    assert "artifact_code" in schema["properties"]
    assert "artifact_code" in schema["required"]
    assert "measured_value" in schema["properties"]
