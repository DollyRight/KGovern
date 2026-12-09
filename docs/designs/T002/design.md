# T002 Design: M2 最小可运行骨架与测试接缝

## 测试接缝（Seam）

1. **模块引擎接缝（`ModuleRegistry` + `OntologyService`）**：从磁盘目录（`builtins/` + 用户模块目录）加载声明式 YAML 模块包，校验依赖 DAG、解析跨模块字段引用、生成 JSON Schema，验证零改核心扩展与零业务词。
2. **原始数据服务接缝（`RawDataService` + `LocalCasBlobStore`）**：通过应用服务接口和 FastAPI HTTP 路由执行上传、查询、哈希校验、覆盖留版、禁止原地修改与软删除，真实落盘至临时 CAS 卷（遵循 `ADR-0007`）。
3. **数据集校验与导出接缝（`DatasetService` + `Gb48563Validator`）**：验证标准附录 A/B 样例与平台导出的数据集 JSON，输出结构化 `ValidationReport`。
4. **架构不变量静态检查接缝**：AST 扫描 `backend/src/kgovern/` 断言五层 DAG 无反向导入、核心与 `builtins/` 业务词 0 命中、i18n 注册表零改代码扩语种。

## 核心数据模型与文件布局

- `builtins/{core,annotation,metadata}/module.yaml`：纯声明式模块包，遵循统一 `ModuleManifest` schema（含 `id`、`version`、`depends_on`、`namespace`、`classes`、`fields`、`enums`）。
- `modules/_examples/minimal_user_module/module.yaml`：仅用于开发期/TDD 验证零改核心的合成最小用户模块（使用抽象测试词 `CustomArtifact`/`serial_code`，不含具体业务词）。
- `locales/{registry.json,zh-CN/messages.json,en-US/messages.json}`：多语言注册表与首批消息资源。
- `backend/src/kgovern/`:
  - `domain/`：纯模型、端口 `Protocol`、模块引擎（YAML 加载 + Kahn 算法 DAG 环检 + JSON Schema 生成）、GB/T 48563 校验器。
  - `repositories/`：`LocalCasBlobStore`（SHA-256 分桶本地文件存储）、轻量仓储实现（M2 骨架通过稳定 `Protocol` 端口运行，M3 `T009–T015` 接入 PostgreSQL/Alembic）。
  - `application/`：`OntologyService`、`RawDataService`、`DatasetService`（应用层唯一实现）。
  - `interfaces/`：FastAPI 应用与路由（`web/`）、i18n 解析器（`i18n/`）。

## 风险与回滚

- 严格按照 GB/T 48563—2026 原文核对 `M/C/O` 约束（特别注意 `language` 与 `description` 在标准原文中为 `O`，`id` 为 `C`，`annotation_information` 为 `C`，其余按第 6/7/8/9 章原文严格落盘）。
- 本任务仅在独立分支 `feat/T002-m2-skeleton` 实施，不影响 `main`。
