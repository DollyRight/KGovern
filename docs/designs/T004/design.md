# T004 Design: 插件化解析、流式续传与待归档区设计

## 分层与零格式核心边界

- `domain/models/raw_data.py`：扩展 `RawData`（兼容 T002 字段，新增 `department_id`、`business_object_id`、`archive_status`、`parse_status`、`declared_media_type`、`detected_media_type`、`uploader_id`、`references`）及 `OwnershipChangeRecord`、`ResumableUploadSession`。
- `domain/models/parsing.py`：定义统一产物契约 `Locator`、`TextUnit`、`StructureNode`、`AttachmentAsset`、`ParseMetadata`、`PageSize`、`ParsedArtifact`、`ParseAttempt`、`CorrectionDiff`、`ParsedArtifactVersion`。
- `domain/ports/storage.py` & `domain/ports/parser.py`：
  - `BlobStore` 增加 `put_stream(stream) -> tuple[str, int]`（流式写 CAS，内存恒定 O(chunk)）与分片暂存接口；
  - `ParserPlugin` Protocol（`name`、`version`、`tier`、`supported_media_types`、`supports(...)`、`parse(...)`）与 `ParserRegistry`（支持 `importlib.metadata.entry_points(group="kgovern.parsers")` 动态发现 + 运行时注册，核心层完全不含任何具体格式代码）。
- `repositories/parsers/`：
  - `plain_text.py`（通用/纯文本解析插件，tier=`fallback`）
  - `csv_table.py`（结构化表格解析插件，tier=`specialized`，示范行/列定位器）
  - `external_tool.py`（外部工具统一适配插件基座，供 MinerU / pdf-inspector / LibreOffice 按同一契约接入）
- `repositories/blob/local_cas.py`：实现 `put_stream` 与 `ChunkUploadStore`（按 `session_id` 落盘分片、流式合并进 CAS，杜绝 500MB 整包驻留内存）。
- `application/ingestion/service.py`：扩展 `IngestionService`，承载分片断点续传、重复哈希提示、待归档区检索与归属变更留痕、三重格式判定与降级链调度、换解析器重跑、人工校正产物升版。
- `interfaces/web/app.py`：暴露 `/api/raw-data` 列表/归档、`/api/raw-data/uploads` 分片续传、`/api/raw-data/{id}/parse`、`/api/raw-data/{id}/artifacts` 与 `/correct` 路由。

## 测试接缝

1. **插件契约与降级链测试（`test_parser_plugins.py`）**：零改核心注册新格式插件、同文件双解析器契约校验、缺字段拒收、降级至 `unparsed` 并换解析器重跑。
2. **大文件断点续传与待归档区测试（`test_ingestion_workflows.py`）**：真实 512MB 流式中断续传 SHA-256 一致性、待归档区入库/检索/归属留痕、人工校正升版与历史可追溯。
3. **HTTP 集成测试（`test_ingestion_api.py`）**：通过 FastAPI `TestClient` 走通分片上传、归档、解析、校正全链。
