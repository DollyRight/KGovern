# docs 索引

KGovern 的文档根。下表是"每个目录谁写、谁读"的唯一事实源；一个目录只有一个写入者。

| 目录 | 内容 | 唯一写入 | 读者 |
|---|---|---|---|
| `agents/` | 机器约定：issue-tracker / domain / triage-labels / git-workflow | Backlog Maintainer（跑 setup-matt-pocock-skills） | 全员 |
| `specs/` | 需求基线、对齐清单、决策、目录结构 | Issue Monitor | 全员只读 |
| `adr/` | 架构决策（0001-… ，一段话一条，难回退+费解+真实权衡才写） | Designer | 全员只读 |
| `designs/<TASK-ID>/` | 每任务的 spec / design / tasks 三件套（SDD 可追溯） | Designer | Developer / QA / Reviewer |
| `verification/<TASK-ID>/` | QA 验收记录（用例、日志、结论） | QA | PM / Red Teamer |
| `guides/` | 运维、离线部署手册（后置） | 暂空 | 全员 |

不在上表的角色不写 docs：Developer 只写代码 + PR；Code Reviewer / Red Teamer 的结论进群聊与 PR。

## 从哪开始
- 要懂项目在做什么：`specs/requirements.md`（第一~九章）。
- 要懂领域用词：仓库根 `GLOSSARY.md`。
- 要知道为什么这样定：`specs/decisions.md`（需求层结论）+ `adr/`（架构层展开）。
- 要找某任务的规范/设计/验收：`designs/<TASK-ID>/`、`verification/<TASK-ID>/`。
- 要提交代码/推分支/开 PR：`agents/git-workflow.md`（分支命名、护栏、合并权限）。

## 约定来源
`adr/`、`agents/`、`GLOSSARY.md` 的格式遵循 mattpocock/skills（`domain-modeling`、`setup-matt-pocock-skills`、`grill-with-docs`）。任务落表在仓库外的 `TASKS.md`，`designs/<TASK-ID>/` 在任务行挂链接以便追溯。
