# T002 Spec: M2 骨架可跑（内置三模块、最小本体、原始数据、48563 校验导出）

- **Task ID**: `T002`
- **Traceable Specs**: `docs/specs/requirements.md` 2.0（只谈机制）、2.4（模块化机制）、2.5（标识规则）、2.8（扩展机制）、2.10（高内聚低耦合）、3.2/3.2a（接入与原始数据）、5.2-4（48561 类型）、5.2-6（48563 格式要求）、第六章 6.1/6.2/6.4；`docs/architecture.md`
- **Related ADRs**: `ADR-0001`、`ADR-0003`、`ADR-0007`

## 目标

按 `docs/architecture.md` 的五层单向依赖 DAG 搭起 KGovern M2 最小可运行骨架，证明「内置三模块 + 用户自建模块零改核心 + 原始数据不可改/可覆写留版/可删 + GB/T 48563 合规导出」全链成立。

## 验收判据（与 `TASKS.md` T002 一一对应）

1. **内置三模块加载与 DAG 无环**：`builtins/core`、`builtins/annotation`、`builtins/metadata` 可被平台模块引擎加载；`core` 无任何外部依赖；`annotation` 仅依赖 `core`；`metadata` 依赖 `core` 与 `annotation`（标注字段直接引用 `annotation` 4 项，不重复定义）；依赖图环检通过且注入循环依赖包时报错拒绝。
2. **GB/T 48563 逐项对齐**：`builtins/metadata` + `builtins/annotation` 与校验器逐项覆盖 GB/T 48563—2026：
   - 数据集元数据 17 项：`id`(C)、`name`(M)、`hash_value`(M, SHA-256)、`type`(M, GB/T 48561 三值：`通识数据集`/`行业通识数据集`/`行业专识数据集`)、`modality`(M, array)、`language`(O, array)、`technology`(M, array)、`task`(M, array)、`phase`(M, array)、`storage_footprint`(M, number>=0)、`sample_number`(M, integer>=0)、`release_time`(M, YYYY-MM-DD)、`last_modified_time`(M, YYYY-MM-DD)、`version`(M, X.Y.Z)、`license`(M, 5 值枚举：`开源`/`公共授权`/`商业授权`/`仅内部`/`其他`)、`quality_information`(M)、`description`(O)。
   - 样本元数据 8 项：`sample_id`(M)、`sample_content`(M, array of `{modality(M), content(M)}`)、`annotation_information`(C)、`original_time`(M)、`last_modified_time`(M, `>= original_time`)、`source_type`(M)、`source_details`(M)、`generated_data_indicator`(M, bool)。
   - 标注信息元数据 4 项（归属 `annotation`）：`label`(C, array)、`annotation_mode`(C, `人工标注`/`自动标注`/`半自动标注`/`其他`)、`annotation_tool`(C)、`annotator_type`(C, `普通标注人员`/`专业标注人员`/`行业领域专家`/`其他`)。
3. **原始数据受管能力**：上传原始文件后返回唯一 ID 与 SHA-256 哈希，支持按 ID 查询和字节级哈希校验；内容不可原地修改（拒绝原地改写）；支持覆盖上传（生成新版本，旧版本与哈希永久可追溯）和软删除（留删除记录，仍可查历史审计信息）。
4. **零改核心扩展与零业务词扫描**：新增最小用户模块包（放置于 `modules/_examples/`，如 `sample_custom` 含自定义类与属性），不修改 `backend/src/kgovern/` 任意一行代码即可注册加载、生成 JSON Schema 并校验通过；核心代码目录与 `builtins/` 业务词扫描返回 0 命中；五层依赖方向静态导入检查 0 反向依赖。
5. **数据集元数据 JSON 导出与 48563 校验报告**：可导出符合 GB/T 48563 附录 A/B 的数据集元数据 JSON（同时用标准原文附录 A/B 样例做合规回归），校验器输出结构化校验报告（0 个 M 项缺失、0 个值域越界）；缺失 M 项或值域越界（如非法 `type`、`license`、非 SHA-256、非 `X.Y.Z`）精确报错。
6. **双入口与 i18n 骨架**：Web（FastAPI）与应用服务层走同一唯一实现；错误码与展示文案从 `locales/{registry.json,zh-CN,en-US}` 加载，不硬编码可见文案；前端 `frontend/` 搭好最小 Vite + Vue 3 + TS 目录基座配置（不阻塞后端验收）。
*** Add File: /mnt/e/cc/projects/KGovern-feat-T002-m2-skeleton/docs/designs/T002/design.md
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
  - `repositories/`：`LocalCasBlobStore`（SHA-256 分桶本地文件存储）、内存/文件元数据仓储（M2 骨架轻量落地，M3 `T009–T015` 接入 PostgreSQL/Alembic，端口 `Protocol` 保持稳定）。
  - `application/`：`OntologyService`、`RawDataService`、`DatasetService`（应用层唯一实现）。
  - `interfaces/`：FastAPI 应用与路由（`web/`）、i18n 解析器（`i18n/`）。

## 风险与回滚

- 严格按照 GB/T 48563—2026 原文核对 `M/C/O` 约束（特别注意 `language` 与 `description` 在标准原文中为 `O`，`id` 为 `C`，`annotation_information` 为 `C`，其余按第 6/7/8/9 章原文严格落盘）。
- 本任务仅在独立分支 `feat/T002-m2-skeleton` 实施，不影响 `main`。
*** Add File: /mnt/e/cc/projects/KGovern-feat-T002-m2-skeleton/docs/designs/T002/tasks.md
# T002 Tasks（TDD 竖切推进）

1. **工程依赖与分层骨架**：在 `backend/pyproject.toml` 加入 `fastapi`、`pydantic`、`pyyaml`、`python-multipart`，创建 `backend/src/kgovern/` 五层包结构与 `locales/`。
2. **竖切 1 — 内置三模块与模块引擎**：先写失败测试（加载 `builtins/{core,annotation,metadata}`、DAG 无环/有环拒载、字段与 48563 逐项比对、最小用户模块零改核心加载与 JSON Schema 生成），再实现 `builtins/*/module.yaml` 与 `domain/modules/`。
3. **竖切 2 — 原始数据 CAS 受管能力**：先写失败测试（上传、按 ID 查询、SHA-256 校验、禁止原地修改、覆盖上传留历史版本、软删除与留痕），再实现 `LocalCasBlobStore`、`RawDataService` 与 FastAPI 路由。
4. **竖切 3 — 48563 校验器与数据集导出**：先写失败测试（附录 A/B 官方样例通过、缺失 M 项与越界报错、`id` 条件必填 `C` 回归、导出 JSON + 校验报告），再实现 `Gb48563Validator`、`DatasetService` 与 FastAPI 导出路由。
5. **竖切 4 — 架构不变量与 i18n 回归测试**：编写 AST 五层反向依赖扫描、核心零业务词扫描、零改代码新增第三语种测试，跑全量 pytest 验证通过。
