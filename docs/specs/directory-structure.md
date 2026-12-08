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
│   ├── specs/                    # 规范基线（requirements/decisions/alignment/本文件）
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