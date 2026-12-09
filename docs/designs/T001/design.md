# T001 Design: TerminusDB 三门禁自动化验证方案

## 测试接缝（Seam）

PoC 测试直接通过 HTTP REST API（Document API + WOQL + Log/Commit API + 社区版离线导出/导入命令）驱动真实的 TerminusDB 社区版容器，并启用第二个独立空库容器作为「空库导入还原」验证目标，避免任何 mock 假绿。

## 验证链路设计

1. **环境编排**：
   - 启动源容器（TerminusDB 社区版，独立卷/目录）与目标空库容器（全新空数据目录、隔离端口），验证离线迁移零共享状态。
2. **门禁①（存查两跳）**：
   - 定义 3 个抽象文档类 `AlphaNode`、`BetaNode`、`GammaNode` 及有向关系 `links_beta`、`links_gamma`；
   - 写入多组节点（含干扰节点）后通过 WOQL 执行 2 跳查询，断言精确命中预期路径与目标节点。
3. **门禁②（改版与时间旅行）**：
   - 对目标 `AlphaNode` 连续提交 3 次修改（`status = v1 / v2 / v3`，携带规范前缀提交消息 `[P-POC-001..003]`）；
   - 通过 `/api/log/{org}/{db}` 拉取提交记录，再逐一通过 `/api/document/{org}/{db}/local/commit/{commit_id}`（及 WOQL commit 路径）读取 3 个历史版本并断言字段完全还原。
4. **门禁③（整库离线导出含历史 + 标准 Turtle 校验）**：
   - **离线全历史迁移**：使用 TerminusDB 社区版 `terminusdb push` / `terminusdb pull`（或本地裸库归档 / 存储层导出导入）将整库导出为离线归档文件，在全新空库容器内导入后断言全部 3 个历史 `commit_id` 与各版实体内容完全一致；
   - **单版本标准 RDF 导出**：实测社区版 `terminusdb triples dump` 与 Python 适配层导出 Turtle，用 `rdflib` 解析并断言三元组完整。
5. **触发备选条件**：
   - 若 TerminusDB 三门禁全过 → 锁定 TerminusDB（主选），记录社区版边界与适配层职责；
   - 若任一门禁不过 → 启用本地 `tugraph/tugraph-runtime-centos7:4.5.0` 跑同一套三条门禁并形成对比结论。

## 涉及文件

- `docs/designs/T001/spec.md`、`design.md`、`tasks.md`、`poc-report.md`
- `backend/pyproject.toml`
- `backend/scripts/poc_t001/run_poc.py`
- `backend/tests/poc_t001/test_terminusdb_gates.py`

## 风险与回滚

- 社区版 CLI 子命令因小版本差异需在容器内实测确认；所有 PoC 改动隔离在 `feat/T001-terminusdb-poc` 分支，随时可回滚不影响 `main`。
