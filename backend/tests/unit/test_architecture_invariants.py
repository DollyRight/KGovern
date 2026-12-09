import ast
import json
from pathlib import Path

from kgovern.interfaces.i18n.translator import Translator

REPO_ROOT = Path(__file__).resolve().parents[3]
PKG_ROOT = REPO_ROOT / "backend" / "src" / "kgovern"
ALLOWED_IMPORTS = {
    "storage": {"storage"},
    "repositories": {"repositories", "storage", "domain"},
    "domain": {"domain"},
    "application": {"application", "domain"},
    "interfaces": {"interfaces", "application", "domain", "repositories"},
}
BUSINESS_WORDS = ("设备", "材料", "工艺", "机加", "增材", "equipment", "material")


def _layer_of(path: Path) -> str | None:
    rel = path.relative_to(PKG_ROOT)
    return rel.parts[0] if rel.parts and rel.parts[0] in ALLOWED_IMPORTS else None


def test_five_layer_imports_form_strict_dag() -> None:
    for file_path in PKG_ROOT.rglob("*.py"):
        source_layer = _layer_of(file_path)
        if source_layer is None:
            continue
        tree = ast.parse(file_path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            targets: list[str] = []
            if isinstance(node, ast.Import):
                targets = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                targets = [node.module]
            for target in targets:
                if target.startswith("kgovern."):
                    parts = target.split(".")
                    if len(parts) > 1 and parts[1] in ALLOWED_IMPORTS:
                        target_layer = parts[1]
                        assert target_layer in ALLOWED_IMPORTS[source_layer], (
                            f"{file_path}: {source_layer} cannot import {target_layer}"
                        )


def test_core_and_builtins_contain_zero_business_words() -> None:
    for root in (PKG_ROOT, REPO_ROOT / "builtins", REPO_ROOT / "frontend" / "src"):
        for file_path in root.rglob("*"):
            if file_path.is_file() and file_path.suffix in {".py", ".yaml", ".yml", ".ts", ".vue"}:
                text = file_path.read_text(encoding="utf-8")
                for word in BUSINESS_WORDS:
                    assert word not in text, f"Forbidden business word '{word}' in {file_path}"


def test_i18n_supports_fallback_and_third_locale_without_code_changes(tmp_path: Path) -> None:
    translator = Translator(REPO_ROOT / "locales")
    assert translator.translate("app.name", "zh-CN") == "知识治理平台"
    assert translator.translate("app.name", "fr-FR") == "知识治理平台"
    assert translator.translate("missing.key", "en-US") == "missing.key"

    (tmp_path / "zh-CN").mkdir()
    (tmp_path / "en-US").mkdir()
    (tmp_path / "fr-FR").mkdir()
    (tmp_path / "registry.json").write_text(
        json.dumps({"default": "zh-CN", "fallback": ["zh-CN", "en-US"], "languages": ["zh-CN", "en-US", "fr-FR"]}),
        encoding="utf-8",
    )
    (tmp_path / "zh-CN" / "messages.json").write_text('{"app.name": "知识治理平台"}', encoding="utf-8")
    (tmp_path / "en-US" / "messages.json").write_text('{"app.name": "Knowledge Governance"}', encoding="utf-8")
    (tmp_path / "fr-FR" / "messages.json").write_text('{"app.name": "Gouvernance"}', encoding="utf-8")
    assert Translator(tmp_path).translate("app.name", "fr-FR") == "Gouvernance"
