# T004 Spec: 数据接入与解析适配（解析器插件机制、待归档区、断点续传与校正）

- **Task ID**: `T004`
- **Target Branch**: `develop`（开发分支 `feat/T004-ingestion-parsers`）
- **Traceable Specs**: `docs/specs/requirements.md` 2.0（只谈机制）、2.8（扩展机制）、3.2（接入）、3.2a（原始数据管理）、3.2b（数据类型兼容与解析适配）；`docs/architecture.md`、`ADR-0003`、`ADR-0007`

## 目标

在 `T002` 原始数据 CAS 底座之上补齐完整的数据接入与解析适配机制：核心层零具体格式逻辑，所有解析器（含外部工具适配器）通过统一插件协议与 `kgovern.parsers` 入口点注册；支持 >500MB 分片断点续传、待归档区入库与归属流转留痕、解析降级链（保底“仅存原件 + 未解析”）及解析产物版本化人工校正。

## 验收判据（与 `TASKS.md` T004 逐项对应）

1. **零改核心新增解析器插件**：新增一种格式的解析器只需编写实现 `ParserPlugin` 协议的插件并注册（`ParserRegistry.register` 或 `kgovern.parsers` entry point），`backend/src/kgovern/domain/` 与 `application/` 零改动。
2. **统一解析产物契约**：任意解析器输出必须满足 `ParsedArtifact` 契约（含 `text_units`、`structures`、`locator`、`attachments`、`parse_metadata`、`encoding`、`language`、`page_size`、`unit`），缺必填项即校验失败；同一文件经不同解析器均产出合法统一契约。
3. **>500MB 大文件断点续传**：分片上传 500MB+ 文件并在中途中断，查询已上传分片后继续上传剩余分片并完成落盘，最终 CAS 哈希与字节大小和一次性流式上传完全一致。
4. **待归档区与原始数据管理**：未指定业务对象的文件可入库至 `pending_archive` 状态，支持多条件检索，后续归入业务对象后转为 `archived` 且归属变更留痕。
5. **降级链与换解析器重跑**：专用 → 通用 → 纯文本降级链均失败时，自动降级为 `unparsed`（仅存原件、原件哈希可校验、记录各级失败原因），后续注册或指定其他解析器可重跑成功。
6. **解析产物人工校正与版本溯源**：人工校正解析产物后生成新产物版本（`v2`），记录原值/新值差异与校正说明，历史产物版本（`v1`）不可变且可回溯查询。
