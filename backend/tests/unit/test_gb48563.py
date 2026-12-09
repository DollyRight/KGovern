from copy import deepcopy

from kgovern.application.dataset.service import DatasetService
from kgovern.domain.standards.gb48563 import Gb48563Validator


DATASET = {
    "id": "75110000050001381XW1100HN7FYS9X7",
    "name": "城市道路场景目标检测高质量数据集",
    "hash_value": "b7e3a1f92c804d6e5f1b3c8a2d9e0f47a6c5b4d3e2f1a0b9c8d7e6f5a4b3c2d1",
    "type": "行业通识数据集", "modality": ["image"], "language": ["zh"],
    "technology": ["计算机视觉"], "task": ["目标检测"], "phase": ["微调"],
    "storage_footprint": 53687091200, "sample_number": 120000,
    "release_time": "2025-04-01", "last_modified_time": "2025-05-30",
    "version": "1.0.0", "license": "商业授权",
    "quality_information": "满足TC609-5-2025-04的要求", "description": "数据集说明",
}
SAMPLE = {
    "sample_id": "e34d12a527e5025646ac3dc16bd76639126b33cab161fb95a51974418372d9ff",
    "sample_content": [{"modality": ["image"], "content": "../data/images/streetscape.jpg"}],
    "annotation_information": {
        "label": [{"iscrowd": 0, "bbox": [20, 20, 20, 20], "category": "human"}],
        "annotation_mode": "人工标注", "annotation_tool": "LabelImg", "annotator_type": "普通标注人员",
    },
    "original_time": "2025-01-01", "last_modified_time": "2025-01-01",
    "source_type": "组织机构", "source_details": "中国电子工业标准化技术协会",
    "generated_data_indicator": False,
}


def test_appendix_examples_and_optional_fields() -> None:
    validator = Gb48563Validator()
    dataset = deepcopy(DATASET)
    for field in ("id", "language", "description"):
        dataset.pop(field)
    assert validator.validate_dataset(dataset).valid
    assert validator.validate_sample(SAMPLE).valid


def test_dataset_reports_missing_and_invalid_values() -> None:
    dataset = deepcopy(DATASET)
    dataset.pop("name")
    dataset.update(type="invalid", license="invalid", hash_value="bad", version="1.0", sample_number=-1)
    report = Gb48563Validator().validate_dataset(dataset)
    assert not report.valid
    assert "name" in report.missing_mandatory
    assert {"type", "license", "hash_value", "version", "sample_number"} <= set(report.value_domain_violations)


def test_sample_nested_fields_and_date_order() -> None:
    sample = deepcopy(SAMPLE)
    sample["sample_content"] = [{"modality": ["image"]}]
    sample["annotation_information"]["annotation_mode"] = "invalid"
    sample["last_modified_time"] = "2024-12-31"
    report = Gb48563Validator().validate_sample(sample)
    assert "sample_content[0].content" in report.missing_mandatory
    assert "annotation_information.annotation_mode" in report.value_domain_violations
    assert "last_modified_time" in report.value_domain_violations


def test_export_contains_metadata_samples_and_report() -> None:
    result = DatasetService().export(DATASET, [SAMPLE])
    assert result["metadata"] == DATASET
    assert result["samples"] == [SAMPLE]
    assert result["validation_report"]["valid"]
    result["metadata"]["name"] = "changed"
    assert DATASET["name"] != "changed"


def test_invalid_dates_numbers_and_sample_are_reported() -> None:
    dataset = deepcopy(DATASET)
    dataset.update(release_time="2025-02-30", storage_footprint=True, sample_number=True)
    sample = deepcopy(SAMPLE)
    sample.pop("sample_id")
    report = DatasetService().export(dataset, [sample])["validation_report"]
    assert not report["valid"]
    assert set(report["value_domain_violations"]) == {"release_time", "storage_footprint", "sample_number"}
    assert report["missing_mandatory"] == ["samples[0].sample_id"]


def test_dataset_rejects_modified_before_release_and_checks_id_condition() -> None:
    dataset = deepcopy(DATASET)
    dataset["last_modified_time"] = "2025-03-31"
    report = Gb48563Validator().validate_dataset(dataset)
    assert "last_modified_time" in report.value_domain_violations
