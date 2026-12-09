# T004 Tasks（TDD 竖切）

1. **竖切 1 — 统一产物契约与解析器插件机制**：先写失败测试（统一契约必填校验、零改核心新增插件、双解析器产出同契约、降级链失败保底 `unparsed`），再实现 `domain/models/parsing.py`、`domain/ports/parser.py` 及 `repositories/parsers/{plain_text,csv_table,external_tool}.py` 并注册 `pyproject.toml` entry points。
2. **竖切 2 — 待归档区、归属留痕与产物人工校正**：先写失败测试（待归档入库/查询/归属变更留痕、解析失败降级与换解析器重跑、人工校正生成 v2 并保留 v1 差异溯源），再扩展 `RawData`、`InMemoryRawDataRepository` 与 `IngestionService`。
3. **竖切 3 — >500MB 分片断点续传**：先写失败测试（512MB 中断→查进度→续传→完成并与流式单次上传 SHA-256 完全一致），再实现 `LocalCasBlobStore.put_stream` 与分片暂存续传流程。
4. **竖切 4 — FastAPI 路由与全量验证**：接入 `/api/raw-data/*` 路由，补充 `tests/integration/test_ingestion_api.py`，跑全量 `pytest`（含 AST 五层 DAG 与零业务词检查）并提 PR 至 `develop`。
