# KGovern 系统架构与工程目录规范（v1.0）

> 本文件为 KGovern 的正式架构与目录基线，承接 `docs/specs/requirements.md`（第一~九章）、`docs/specs/decisions.md`、`docs/adr/0001–0007` 与 `GLOSSARY.md`。所有 M2–M4 实现任务（`T002`–`T022`）均按此结构落代码与测试。

---

## 1. 总体架构与单向依赖 DAG

平台坚持 **单治理核心 + 双入口对等（Web / MCP）+ 五层单向依赖**（反向依赖一律禁止，构建期自动检测）：

```text
┌──────────────────────┐        ┌──────────────────────────────┐
│   Web UI             │        │   外部 MCP 宿主              │
│   Vue 3 + TS + Vite  │        │   (Codex / Claude Code / pi) │
└──────────┬───────────┘        └──────────────┬───────────────┘
           │ HTTP / REST                       │ MCP (Streamable HTTP / OAuth 2.1)
           ▼                                   ▼
┌──────────────────────────────────────────────────────────────┐
│  interfaces/         薄适配层（web/ + mcp/ + auth/ + i18n）   │
│                      零业务逻辑；两入口调用同一应用服务         │
├──────────────────────────────────────────────────────────────┤
│  application/        应用服务层（每个能力唯一一份实现）         │
│                      编排事务、权限校验、审计横切、Outbox 投递  │
├──────────────────────────────────────────────────────────────┤
│  domain/             领域层（纯 Python，零数据库/框架导入）     │
│                      受管对象模型、状态机、权限判定、国标校验    │
├──────────────────────────────────────────────────────────────┤
│  repositories/       仓储端口与适配器（图库/关系库/对象/LLM）    │
├──────────────────────────────────────────────────────────────┤
│  storage/            基础设施（PG 迁移/连接池/Outbox/CAS 卷）   │
└──────────────────────────────────────────────────────────────┘
       │                        │                        │
       ▼                        ▼                        ▼
┌──────────────┐       ┌────────────────┐       ┌────────────────┐
│ PostgreSQL   │       │ TerminusDB CE  │       │ CAS 本地卷      │
│ 流程/RBAC/   │──────►│ schema/instance│       │ 原始文件(>500M) │
│ 审计/Outbox  │Outbox │ /governance 图 │       │ 解析产物/快照   │
└──────────────┘       └────────────────┘       └────────────────┘
                                                         ▲
                                 外部可选（非必需）：OpenAI 兼容 LLM API
```

**硬性架构不变量（可自动化检查）**
1. **零业务词核心**：`backend/src/kgovern/`、`frontend/src/`、`builtins/` 中不得出现具体业务词汇（设备、材料、工艺等）；业务内容只存在于运行时加载的用户模块包。
2. **依赖方向严格 DAG**：`interfaces -> application -> domain <- repositories -> storage`（`domain` 定义端口 Protocol，`repositories` 实现端口，`application` 经依赖注入组装）。
3. **双入口唯一实现**：Web 路由（`interfaces/web/`）与 MCP 工具（`interfaces/mcp/`）均只能调用 `application/` 下的同一组 UseCase/Service，禁止在任意一侧私写业务规则或直连存储。
4. **全项目 i18n 外置**：机器值（ID、枚举、`change_type`、状态码、错误码）恒英文；展示文案全部读取 `locales/` 注册表与翻译包，零硬编码用户可见字符串。

---

## 2. 仓库正式目录结构

仓库根目录**不放置任何语言专属的 manifest 或 lockfile**（无根级 `pyproject.toml`、`uv.lock`、`package.json`），前后端工程各自独立封装于 `backend/` 与 `frontend/`：

```text
KGovern/
├── README.md
├── LICENSE
├── GLOSSARY.md                      # 领域唯一词表（单上下文）
├── docs/
│   ├── README.md                    # 文档索引与唯一写入者矩阵
│   ├── architecture.md              # 本文件：正式系统架构与目录规范
│   ├── adr/                         # 架构决策记录（0001–000N，Designer 维护）
│   ├── agents/                      # 工程协作约定（git-workflow / issue-tracker / triage-labels）
│   ├── specs/                       # 需求基线（Issue Monitor 唯一写入）
│   ├── designs/<TASK-ID>/           # 每任务 spec / design / tasks / 实测报告
│   ├── verification/<TASK-ID>/      # QA 验收记录
│   └── guides/                      # 内网离线部署与运维手册（M4/T021）
├── builtins/                        # 平台内置三基础本体模块（纯声明式，与用户模块严格隔离）
│   ├── core/                        #   抽象内核：顶层类（实体/测量/事件）、标识规则、基类契约
│   ├── annotation/                  #   GB/T 48560 标注模型 + GB/T 48563 §9 标注元数据 4 项
│   └── metadata/                    #   GB/T 48563 数据集 17 项 + 样本 8 项（标注字段引用 annotation）
├── modules/                         # 用户业务模块目录（平台不预置真实业务）
│   └── _examples/                   #   仅放开发期合成测试模块（如最小验收模块，供 M2–M4 TDD/CI）
├── locales/                         # 共享多语言资源与国标术语表（零改代码扩语种，1.12）
│   ├── registry.json                #   语言注册表与回退链（zh-CN -> zh -> en）
│   ├── zh-CN/                       #   中文界面文案、错误码翻译、国标术语默认表
│   └── en-US/                       #   英文界面文案、错误码翻译、国标术语默认表
├── backend/                         # Python 3.12 + uv + FastAPI + Pydantic v2
│   ├── pyproject.toml               #   后端依赖、ruff/mypy/pytest 配置
│   ├── uv.lock                      #   锁定依赖（收口在 backend/，不污染仓库根）
│   ├── src/
│   │   └── kgovern/
│   │       ├── interfaces/          #   【接口层】薄适配，禁止写业务逻辑
│   │       │   ├── web/             #     FastAPI 路由、DTO、断点续传端点、SSE/任务查询
│   │       │   ├── mcp/             #     官方 MCP SDK 语义化工具集（禁止暴露通用查询语言）
│   │       │   ├── auth/            #     内置 OAuth 2.1 授权/资源服务器 + IdentityProvider 接口
│   │       │   └── i18n/            #     语言解析、缺译告警、术语覆盖加载器
│   │       ├── application/         #   【应用服务层】能力唯一实现，横切权限与审计
│   │       │   ├── ontology/        #     本体 CRUD、四入口草案建模、实时校验、样例试跑、对比、导出
│   │       │   ├── ingestion/       #     原始数据上传、断点续传、解析器插件调度、待归档区、人工校正
│   │       │   ├── extraction/      #     本体驱动结构化抽取（工序一）、试抽校准、候选区、结构化记录
│   │       │   ├── dataset/         #     样本编排（冻结副本）、快照版本、48563 导出、48560 标注（工序二）
│   │       │   ├── graph/           #     双路径图谱构建、临时区预演、四元组绑定、跨图引用与查询
│   │       │   ├── governance/      #     提案与分层审批、版本演化、四粒度回滚、43697 分级、48562 质评、审计与删除
│   │       │   └── agent/           #     知识治理 Agent 编排（外部 OpenAI 兼容 API，缺省可降级）
│   │       ├── domain/              #   【领域层】纯 Python + Pydantic，零存储/Web/MCP 依赖
│   │       │   ├── models/          #     四受管对象 + 结构化记录 + 样本 + Release + 治理实体
│   │       │   ├── policies/        #     版本语义(4.2a)、风险分层四眼审批(ADR-0005)、RBAC 冲突取最严
│   │       │   ├── standards/       #     42131 建模七特性、43697 分级校验、48561/48562/48563 校验器
│   │       │   ├── modules/         #     模块包解析、DAG 环检、JSON Schema / SHACL / 表单生成器
│   │       │   └── ports/           #     仓储与外部能力抽象 Protocol（GraphStore/BlobStore/Parser/LLM/IdP）
│   │       ├── repositories/        #   【仓储适配层】实现 domain/ports
│   │       │   ├── graph/           #     TerminusDB 适配器（含 urn:kgovern 映射、bundle、triples dump）
│   │       │   ├── relational/      #     PostgreSQL 仓储（提案/审批/RBAC/审计/分级/血缘索引/Outbox）
│   │       │   ├── blob/            #     本地 CAS（SHA-256）默认适配器 + S3/MinIO 预留接口
│   │       │   ├── parsers/         #     部署期插件注册表（entry points）与统一产物契约
│   │       │   └── llm/             #     外部 OpenAI 兼容结构化输出适配器（可缺省）
│   │       └── storage/             #   【存储基础设施】连接池、Alembic 迁移、Outbox Worker、审计表只追加触发器
│   ├── scripts/                     #   后端运维/PoC 脚本（如 poc_t001/）
│   └── tests/                       #   TDD 分层测试（unit / integration / e2e / compliance / poc_t001）
├── frontend/                        # Vue 3 + TypeScript + Vite
│   ├── package.json                 #   前端依赖与构建脚本（Vite / Pinia / Vue Router / vue-i18n）
│   ├── vite.config.ts               #   开发代理与离线静态产物构建配置
│   ├── tsconfig.json
│   └── src/
│       ├── app/                     #   应用启动、路由、权限守卫、OAuth/登录态
│       ├── api/                     #   类型化 REST 客户端、分片续传客户端
│       ├── i18n/                    #   运行时中英切换与 locales 资源接入
│       ├── modules/                 #   按受管对象与主链分页面模块
│       │   ├── raw-data/            #     原始数据管理、上传续传、解析产物校正
│       │   ├── ontology/            #     交互式本体画布（只读/编辑切换、共享+个人布局）、四入口建模向导
│       │   ├── extraction/          #     试抽校准、候选审核（逐条/批量）、结构化记录查看
│       │   ├── dataset/             #     样本编排、48563 元数据、工序二标注工作台、48562 质评
│       │   ├── graph/               #     图谱预演、版本切换、历史浏览、跨图联查、溯源血缘
│       │   └── governance/          #     提案审批中心、分级复核、跨部门授权、哈希链审计导出
│       └── shared/                  #   通用表格、动态表单渲染器（由本体 Schema 驱动）、组件库
└── deploy/                          # 内网离线交付编排（M4/T021）
    ├── docker-compose.yml           #   backend + frontend(nginx) + postgres + terminusdb
    ├── init/                        #   建库、迁移、导入 builtins/{core,annotation,metadata}
    └── offline/                     #   镜像导出/导入脚本（docker save/load）
```

> **命名说明**：原 `docs/specs/directory-structure.md` 草案中的 `core_builtin/` 正式定稿为 `builtins/`（下含 `core/`、`annotation/`、`metadata/`），语义更清晰且同样彻底隔离平台内置三模块与用户模块目录 `modules/`，不引发 `core` 一名三义。

---

## 3. 双存储职责与数据一致性边界

| 存储 | 承载对象 | 权威规则 |
|---|---|---|
| **PostgreSQL** | 用户/角色/部门作用域、OAuth 2.1 客户端与 Token、提案与审批状态、风险分级与待复核清单、原始数据元数据、结构化记录索引与技术版本、数据集元数据与冻结样本记录、标注任务与 48560 日志、48562 质量评分记录、**不可篡改哈希链审计表**、Outbox 队列 | **事务性写前权威（ADR-0002）**。审计表通过数据库触发器/权限硬拒绝 `UPDATE`/`DELETE`，支持每万条分段锚定校验 |
| **TerminusDB CE** | 三层版本化图：`schema`（生效本体定义）、`instance`（图谱实体/关系/SKOS 物化闭包）、`governance`（语义级发布 release 记录与本体依据四元组） | 所有变更均由 PG Outbox 执行器带幂等键写入，写后回填 `commit_id` 至 PG；支持原生存查、任意 `commit_id` 时间旅行、`bundle`/`unbundle` 全历史离线迁移与 `triples dump` 导出 |
| **CAS 本地卷（`BlobStore`）** | 原始文件本体（SHA-256 寻址，永不原地覆盖）、大文件分片暂存区、解析产物文件、离线快照/导出包 | 原始文件只追加新版本文件不改旧文件；预留 S3/MinIO 适配器 |

**URN 标识映射边界（来自 T001 实测）**
- 领域层、PostgreSQL、API/MCP 与 RDF 导出严格使用 `urn:kgovern:schema:<module>:` 与 `urn:kgovern:ent:<type>:`（`requirements.md` 2.5）；
- TerminusDB 仓储适配器（`repositories/graph/`）在库内使用标准前缀（如 `terminusdb:///data/`、`terminusdb:///schema#`），并在节点属性与 Turtle/RDF-XML/JSON-LD 序列化出口完成无损双向映射。

---

## 4. 关键横切机制设计

1. **双入口能力对等（1.9）**：每个应用服务函数接收标准 `RequestContext(actor_id, agent_client_id, roles, dept_scope, locale, entry="web"|"mcp")`，由统一装饰器/中间件执行「鉴权 → 角色作用域判定（多角色冲突取最严）→ 业务执行 → 审计写入」。Web 路由与 MCP 工具均仅做参数反序列化与响应格式化。
2. **扩展与插件边界（ADR-0003）**：
   - 业务本体模块（YAML/JSON：类、属性、SHACL、SKOS、抽取提示、表单）：运行时校验 DAG 无环后注册生效，自动派生 JSON Schema / SHACL / 动态表单 / MCP 工具参数。
   - 文件解析器（PDF/Word/Excel/CSV/时序/代码、MinerU、LibreOffice）与自定义校验器：通过 Python `entry_points`（`kgovern.parsers` / `kgovern.validators`）在部署期注册，遵循统一产物契约与降级链（专用 → 通用 → 纯文本 → 仅存原件）。
3. **鉴权与外部 SSO 接缝（ADR-0004）**：`interfaces/auth/` 内置 OAuth 2.1（Authorization Code + PKCE，签发同时绑定 `sub` 与 `client_id` 的 JWT）和本地账号；认证后端抽象为 `IdentityProvider` Protocol（`authenticate` / `resolve_user` / `sync_groups`），后续接 OIDC/LDAP/AD 仅新增适配器配置。
4. **前端架构（Vue 3 + TypeScript + Vite）**：
   - 构建与部署：Vite 开发期代理至 FastAPI，生产构建为离线纯静态产物交由网关提供；
   - 本体画布（`T003` + `T022` 共用底座）：采用单一交互图组件（Vue Flow / Cytoscape），支持只读/编辑模式切换、共享布局 + 个人临时覆盖（布局作为独立视图数据存 PG，不触发本体语义升版），`T022` 的四入口草案向导与样例试跑直接复用同一画布组件展示草案预览。
5. **可追溯与质量门禁（SDD + TDD）**：
   - 模块依赖 DAG 检查、零业务词扫描、硬编码文案扫描（i18n）均作为 `backend/tests/` 与 CI 的自动化测试项，每次提交自动验证。

---

## 5. 与 T001–T022 任务的映射总览

| 阶段 | 任务 | 主要落盘目录 |
|---|---|---|
| M1 | `T001` 技术栈 PoC（已通过） | `backend/scripts/poc_t001/`、`backend/tests/poc_t001/`、`docs/designs/T001/` |
| M2 | `T002` 骨架可跑 | `builtins/{core,annotation,metadata}/`、`modules/_examples/`、`locales/`、`backend/src/kgovern/{domain,application,repositories,interfaces}/` |
| M3 主链 | `T003`、`T022`、`T004`–`T008` | 对应 `backend/src/kgovern/application/{ontology,ingestion,extraction,dataset,graph}/` 与 `frontend/src/modules/` |
| M3 治理 | `T009`–`T015` | `backend/src/kgovern/{domain/policies,application/governance,repositories/relational,storage}/` |
| 双入口 & 编排 | `T016`–`T018` | `backend/src/kgovern/interfaces/{mcp,auth}/`、`application/agent/` |
| 端到端 & 交付 | `T019`–`T021` | `backend/tests/e2e/`、`modules/_examples/`、`deploy/`、`docs/guides/` |
