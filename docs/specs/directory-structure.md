# KGovern 目录结构草案 v1（编码基线 DAG，供 Designer 正式化）

> 本文件是**需求/规范侧给架构讨论稿**，按基线 `requirements.md` 的 2.10 五层依赖与 2.4 三内置模块落点编码。
> 真正的目录骨架由 Designer 在架构设计阶段定稿；此处先把它对齐到 `2.10` 验收，避免通用骨架返工。

## 依赖方向（承 2.10 规则7，反向一律禁止）

```
接口层（Web 界面 / MCP 网关）
      ↓
应用服务层（能力唯一实现）
      ↓
领域（纯业务概念，无存储 API）
      ↓
仓储（适配层：TerminusDB / PostgreSQL）
      ↓
存储
```

## 目录树（四层各有明确目录 + 三模块独立落点）

```
KGovern/
├── README.md
├── LICENSE
├── docs/
│   ├── README.md                 # docs 索引 + 谁写哪里的地图
│   ├── agents/                   # 机器约定（setup-matt-pocock-skills 产物：issue-tracker/domain/triage-labels）
│   ├── specs/                    # 规范基线（requirements/decisions/alignment/本文件）— Issue Monitor 写
│   ├── adr/                      # 架构决策 0001-…（designer domain-modeling 驱动）— Designer 写，懒建
│   ├── designs/<TASK-ID>/        # 每任务三件套 spec/design/tasks — Designer 写
│   ├── verification/<TASK-ID>/   # QA 验收记录（用例/日志/结论）— QA 写
│   └── guides/                   # 运维手册、部署说明（后续）
├── src/
│   └── kgovern/
│       ├── interfaces/           # 接口层：web/ 与 mcp/ 两侧
│       │   ├── web/
│       │   └── mcp/
│       ├── application/          # 应用服务层：每个能力一份实现
│       ├── domain/               # 领域层：纯概念，无存储 API
│       ├── repositories/         # 仓储层：适配层
│       │   ├── graph/            #   TerminusDB 适配（主选）
│       │   └── relational/       #   PostgreSQL 适配
│       └── storage/              # 存储层：连接与驱动
├── modules/                      # 用户业务本体包（用户自建，平台不预置）
│   └── business/                 #   ← 用户业务本体；内置三模块不放这里（不叫 core，见下）
├── core_builtin/                 # 平台内置三模块（与 modules/* 严格分离）
│   ├── core/                     #   抽象内核：顶层类/标识/机制基类，无业务词
│   ├── annotation/               #   48560 标注能力 + 48563 §9 标注元数据 4 项
│   └── metadata/                 #   48563 数据集17 + 样本8（标注信息引用 annotation）
├── tests/                        # SDD/TDD：与 specs 条目可追溯
├── deploy/                       # 部署编排、离线镜像、初始化脚本
└── scripts/                      # 建库、迁移、导出等辅助脚本
```

## 与 Red Teamer 两条验收的对应

1. **四层各有明确目录**：`interfaces/`（接口层）、`application/`（应用服务）、`domain/`（领域）、`repositories/`（仓储）——四层独立，`storage/` 再细分；`core/annotation/metadata` 在 `core_builtin/`，**不与 `modules/*` 混**，满足"三模块有独立落点"。
2. **deploy 初始化脚本**：`deploy/init` 按基线 `第八章:1536` 声明「导入内置三模块 core/annotation/metadata」。

## 待 Designer 定稿的点
- `core_builtin/` 与 `modules/business/` 命名是否再调整（已消除 `core` 一名三义：用户业务本体目录不叫 `core`）。
- 前端是否现在预留 `interfaces/web/frontend/`。
- 各能力在 `application/` 下的文件粒度。

## 命名决议：`core` 唯一含义
平台"核心"只指 `core_builtin/core/`（抽象内核）。用户业务本体放 `modules/business/`，**不得**再出现名为 `core` 的用户目录——否则 2.10 的 zero-change-core 检查与 grep 断言会把用户目录误判为核心。`src/kgovern/` 下各层代码与 `core_builtin/` 并列，不受此限。

## docs/ 各目录唯一写入者（一个事实源，不并行写）

| 位置 | 唯一写入 | 读者 |
|---|---|---|
| `docs/specs/**` | Issue Monitor | 全员只读 |
| `GLOSSARY.md`、`docs/adr/**` | Designer（domain-modeling 驱动） | 全员只读 |
| `docs/designs/<TASK-ID>/**` | Designer | Developer/QA/Reviewer |
| `docs/verification/<TASK-ID>/**` | QA | PM/Red Teamer |
| `docs/agents/**` | Backlog Maintainer（跑 setup-matt-pocock-skills 产出） | 全员 |
| `docs/guides/**` | 后置（暂空） | 全员 |

Developer 不写 docs（只写代码+PR）；Code Reviewer / Red Teamer 的结论进群聊与 PR，不进 docs。

## GLOSSARY 与 ADR 落地约定（对齐 mattpocock/skills 原文）
- **`GLOSSARY.md` 放仓库根**（单上下文默认位，见 `setup-matt-pocock-skills/domain.md`）；由 domain-modeling 懒创建，首条术语解析时才建。
- **`docs/adr/`** 只放"难回退 + 费解 + 真实权衡"三条同时成立的架构决策；一段话即可；决策变更时新 ADR 列旧做法进 Considered Options 并删旧 ADR（git 留档），不并存；编号扫目录取最大+1。见 `domain-modeling/ADR-FORMAT.md`。
- **`docs/agents/`** 三件（issue-tracker/domain/triage-labels）由 Backlog Maintainer 跑 `setup-matt-pocock-skills` 生成；tracker 选「Other：本地任务表 `TASKS.md`」。