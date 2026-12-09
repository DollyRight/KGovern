# T001 技术栈 PoC 实测报告与选型结论

- **Task ID**: `T001`（对应 `docs/specs/alignment-checklist.md` F1 / F2、`docs/specs/decisions.md` D4 / D5 / D6）
- **实测日期**: 2026-12-09
- **实测候选**: `terminusdb/terminusdb-server:v12.0.9`（社区版，storage version `2`，`terminusdb_store 0.19.8`）
- **选型结论**: **正式锁定 TerminusDB（社区版）为主图存储；不触发 TuGraph 备选切换。**

## 一、三条门禁实测结果

一键复现命令：`backend/.venv/bin/python backend/scripts/poc_t001/run_poc.py`（或 `cd backend && uv run python scripts/poc_t001/run_poc.py`，全套 4 条自动化测试零 mock，双隔离 Docker 容器实测全通过）。

| 门禁 | 对应验收项 | 实测方法 | 结果 |
|---|---|---|---|
| 门禁① 存查两跳 | `TASKS.md` T001 #2 | 定义 3 类实体（`AlphaNode` / `BetaNode` / `GammaNode`）与 2 类关系（`links_beta` / `links_gamma`），含干扰节点，执行 WOQL 两跳查询 | **PASS**（精确命中唯一路径 `A1 -> B1 -> G1`） |
| 门禁② 改版看历史 | `TASKS.md` T001 #3 | 对 `AlphaNode/A1` 连续提交 3 版（`v1` / `v2` / `v3`，携带 `[P-POC-001..003]` 提交消息），经 `/api/log` 与 `/api/document/.../local/commit/{cid}` 分别读取三版状态 | **PASS**（三版字段值与提交元数据精确还原） |
| 门禁③ 整库导出含历史（F2） | `TASKS.md` T001 #4 | 在源容器执行 `terminusdb bundle admin/kgovern_poc_src`，将单文件 `.bundle` 拷贝至全新隔离的空库容器执行 `terminusdb unbundle`，通过 HTTP API 核对全部 commit 列表、历史文档与两跳查询 | **PASS**（全部 4 个 commit ID、author、message、历史实体内容逐字段一致） |
| 附加验证：标准 RDF/Turtle 导出 | 国标交付兼容（D1/D5） | 对 `branch/main/instance` 及历史 `commit/{v1_cid}/instance` 执行 `terminusdb triples dump` 并以 `rdflib.Graph().parse(..., format="turtle")` 解析校验 | **PASS**（主分支及任意历史 commit 均可导出合法 Turtle） |

## 二、修正 `decisions.md` D5 的两项一手事实与 M2 工程约束

1. **社区版原生能力超预期**：此前 `decisions.md` D5 推测 `bundle`/`unbundle` 与 `triples dump` 可能受限于企业版；本次在 `v12.0.9` 社区版容器内实测确认，**`terminusdb bundle/unbundle`（含完整历史图层）与 `terminusdb triples dump --format turtle`（支持按 commit 导出）均在社区版原生可用**，离线灾备与国标 Turtle 交付均无需转向备选图库。
2. **URN 前缀工程约束（供 M2 仓储适配层规避）**：实测发现 TerminusDB 库级 `@base` / `@schema` 前缀校验不接受 `urn:kgovern:...` 这类无 `//` 的 URN scheme（返回 `api:InvalidPrefix`）。因此 M2 仓储层应采用标准库前缀（如 `terminusdb:///data/`、`terminusdb:///schema#`）存储，同时在实体字段与 RDF 导出适配层中严格维护并序列化 `requirements.md` 2.5 规定的 `urn:kgovern:schema:<module>:` 与 `urn:kgovern:ent:<type>:` 规范标识。
3. **HTTP 客户端与离线部署备注**：Python `httpx` 客户端连接本地容器时须显式配置 `trust_env=False`（或配准 `NO_PROXY`），避免继承宿主机代理环境变量导致访问回环端口失败。

## 三、关于备选方案 TuGraph

因主选 TerminusDB 社区版三条门禁及 Turtle 补充验证全部通过（且按既定策略仅在任一门禁不通过时触发 TuGraph 对比验证），本任务直接锁定 TerminusDB。仓储层仍遵循 `requirements.md` 2.10 与 `ADR-0002`（PostgreSQL 事务权威 + Outbox）保持领域层与图库 API 解耦。
