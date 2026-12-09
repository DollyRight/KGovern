# T001 Spec: M1 技术栈 PoC（TerminusDB 主选、TuGraph 备选）

- **Task ID**: `T001`
- **Traceable Specs**: `docs/specs/requirements.md` 第四章 4.2 / 4.3 / 4.3a；`docs/specs/decisions.md` D4 / D5 / D6 / D7 / F1；`docs/specs/alignment-checklist.md` F1 / F2；第七章 M1
- **Related ADRs**: `docs/adr/0001-python-backend-vue-frontend-monorepo.md`、`docs/adr/0002-postgres-write-authority-with-outbox.md`

## 目标

以可重复执行的自动化 PoC 与断言测试，实测主选图库 **TerminusDB 社区版** 是否满足 KGovern 的版本管理、时间旅行与离线历史迁移门禁（F1/F2），输出带实测日志与数据依据的技术栈锁定结论。若任一门禁不通过，则立即启用本地已有的备选镜像 **TuGraph** 跑同一套三条门禁并形成对比结论。

## 门禁与验收判据（与 TASKS.md T001 一一对应）

1. **可重复执行**：提供一键运行脚本与自动化 `pytest` 测试套件，输出三条门禁的通过/失败状态与完整日志。
2. **门禁①（存查两跳）**：定义至少 3 类实体及 2 类有向关系（使用通用抽象测试类型，不含具体业务词如设备/材料/工艺），写入实例数据后执行两跳图查询，断言返回精确的目标实体集合与关系路径。
3. **门禁②（改版与时间旅行）**：对同一实体连续修改 3 个版本（`v1 -> v2 -> v3`，共 3 次提交），查询提交历史并按指定历史 `commit_id` 分别读取 `v1`、`v2`、`v3` 的实体状态，断言每次读取均精确还原该版本属性值且不互相污染。
4. **门禁③（整库离线导出含历史版本，对应 F2）**：
   - 使用 TerminusDB 社区版原生离线导出/归档能力，导出后在**全新空库实例**中导入还原；
   - 断言还原后的新库能够查询全部 3 个历史 `commit_id` 且各版本实体内容与原库逐字段一致；
   - 同步验证社区版导出标准 RDF（Turtle）的可行性（CLI 或适配层导出指定版本为可被 `rdflib` 解析的合法 Turtle），明确记录社区版原生能力与适配层分工；
   - 若导出不包含历史，必须明确记录失败证据并给出替代方案。
5. **选型结论**：形成书面选型报告（`docs/designs/T001/poc-report.md`），明确给出「锁定 TerminusDB / 转向 TuGraph / 需补充验证」结论与实测证据。

## 边界与约束

- 测试实体与关系名须使用平台通用术语（如 `AlphaNode` / `BetaNode` / `GammaNode`），遵守 `requirements.md` 2.0 平台核心不出现业务词的硬约束。
- PoC 代码自包含于本分支的 `backend/scripts/poc_t001/` 与 `backend/tests/poc_t001/`，符合 `docs/architecture.md` 的 `backend/` 分离布局，不提前污染未来 M2 的正式领域层代码。
