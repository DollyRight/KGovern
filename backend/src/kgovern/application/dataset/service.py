from copy import deepcopy
from typing import Any

from kgovern.domain.standards.gb48563 import Gb48563Validator


class DatasetService:
    def __init__(self, validator: Gb48563Validator | None = None) -> None:
        self.validator = validator or Gb48563Validator()

    def export(self, metadata: dict[str, Any], samples: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        samples = samples if samples is not None else []
        report = self.validator.validate_dataset(metadata)
        for index, sample in enumerate(samples):
            sample_report = self.validator.validate_sample(sample)
            for category in ("missing_mandatory", "value_domain_violations", "errors"):
                getattr(report, category).extend(
                    f"samples[{index}].{path}" for path in getattr(sample_report, category)
                )
        return {"metadata": deepcopy(metadata), "samples": deepcopy(samples), "validation_report": report.to_dict()}
