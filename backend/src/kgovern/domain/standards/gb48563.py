from dataclasses import asdict, dataclass, field
from datetime import date
import math
import re
from typing import Any


@dataclass
class ValidationReport:
    missing_mandatory: list[str] = field(default_factory=list)
    value_domain_violations: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not (self.missing_mandatory or self.value_domain_violations or self.errors)

    def to_dict(self) -> dict[str, Any]:
        return {"valid": self.valid, **asdict(self)}


class Gb48563Validator:
    def validate_dataset(self, metadata: dict[str, Any]) -> ValidationReport:
        report = ValidationReport()
        strings = ("name", "quality_information")
        arrays = ("modality", "technology", "task", "phase")
        for name in strings:
            self._check(metadata, name, lambda value: isinstance(value, str) and bool(value.strip()), report)
        for name in arrays:
            self._check(metadata, name, self._array, report)
        for name in ("id", "description"):
            self._check(metadata, name, lambda value: isinstance(value, str) and bool(value.strip()), report, required=False)
        self._check(metadata, "language", self._array, report, required=False)
        self._check(metadata, "hash_value", lambda value: isinstance(value, str) and bool(re.fullmatch(r"[a-fA-F0-9]{64}", value)), report)
        self._check(metadata, "type", lambda value: value in ("通识数据集", "行业通识数据集", "行业专识数据集"), report)
        self._check(metadata, "license", lambda value: value in ("开源", "公共授权", "商业授权", "仅内部", "其他"), report)
        self._check(metadata, "version", lambda value: isinstance(value, str) and bool(re.fullmatch(r"\d+\.\d+\.\d+", value)), report)
        self._check(metadata, "storage_footprint", lambda value: type(value) in (int, float) and math.isfinite(value) and value >= 0, report)
        self._check(metadata, "sample_number", lambda value: type(value) is int and value >= 0, report)
        for name in ("release_time", "last_modified_time"):
            self._check(metadata, name, self._date, report)
        release = metadata.get("release_time")
        modified = metadata.get("last_modified_time")
        if self._date(release) and self._date(modified) and modified < release:
            report.value_domain_violations.append("last_modified_time")
        return report

    def validate_sample(self, sample: dict[str, Any]) -> ValidationReport:
        report = ValidationReport()
        for name in ("sample_id", "source_type", "source_details"):
            self._check(sample, name, lambda value: isinstance(value, str) and bool(value.strip()), report)
        for name in ("original_time", "last_modified_time"):
            self._check(sample, name, self._date, report)
        self._check(sample, "generated_data_indicator", lambda value: type(value) is bool, report)
        self._check(sample, "sample_content", lambda value: isinstance(value, list) and bool(value), report)
        if isinstance(sample.get("sample_content"), list):
            for index, content in enumerate(sample["sample_content"]):
                prefix = f"sample_content[{index}]"
                if not isinstance(content, dict):
                    report.value_domain_violations.append(prefix)
                    continue
                self._check(content, "modality", self._array, report, prefix=prefix)
                self._check(content, "content", lambda value: isinstance(value, str) and bool(value.strip()), report, prefix=prefix)
        annotation = sample.get("annotation_information")
        if "annotation_information" in sample:
            if not isinstance(annotation, dict):
                report.value_domain_violations.append("annotation_information")
            else:
                self._check(annotation, "label", lambda value: isinstance(value, list), report, required=False, prefix="annotation_information")
                self._check(annotation, "annotation_mode", lambda value: value in ("人工标注", "自动标注", "半自动标注", "其他"), report, required=False, prefix="annotation_information")
                self._check(annotation, "annotation_tool", lambda value: isinstance(value, str) and bool(value.strip()), report, required=False, prefix="annotation_information")
                self._check(annotation, "annotator_type", lambda value: value in ("普通标注人员", "专业标注人员", "行业领域专家", "其他"), report, required=False, prefix="annotation_information")
        original = sample.get("original_time")
        modified = sample.get("last_modified_time")
        if self._date(original) and self._date(modified) and modified < original:
            report.value_domain_violations.append("last_modified_time")
        return report

    @staticmethod
    def _check(data: dict[str, Any], name: str, predicate: Any, report: ValidationReport, required: bool = True, prefix: str = "") -> None:
        path = f"{prefix}.{name}" if prefix else name
        if name not in data or data[name] is None:
            if required:
                report.missing_mandatory.append(path)
            elif name in data:
                report.value_domain_violations.append(path)
        elif not predicate(data[name]):
            report.value_domain_violations.append(path)

    @staticmethod
    def _array(value: Any) -> bool:
        return isinstance(value, list) and bool(value) and all(isinstance(item, str) and bool(item.strip()) for item in value)

    @staticmethod
    def _date(value: Any) -> bool:
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return False
        try:
            date.fromisoformat(value)
        except ValueError:
            return False
        return True
