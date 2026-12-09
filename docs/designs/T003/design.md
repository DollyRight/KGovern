# T003 Design: 本体管理分层设计与测试接缝

## 测试接缝（Seam）

1. **领域语义接缝（`domain/ontology/{diff,impact,codec}.py`）**：
   - 版本差异计算与兼容性分级（4.2a 规则）；
   - 影响分析引擎（类/属性/关系/约束 + 抽取模板 + 图谱事实合规扫描 + 4.4b 阻断判定）；
   - RDF 编解码（Turtle / RDF-XML / JSON-LD 双向转换、`urn:kgovern:schema:<id>:` 命名空间、SKOS `broaderTransitive` 物化）及 SVG/PNG/CSV 导出。
2. **应用服务接缝（`application/ontology/management.py`）**：
   - `OntologyManagementService` 承载本体 CRUD、提案状态机（`draft` -> `pending` -> `approved`/`rejected`）、版本历史读取、两版对比、影响分析、导入导出、共享布局读写（断言不升版）。
3. **Web API 接缝（`interfaces/web/app.py`）**：
   - 薄 FastAPI 路由：`/api/ontologies` CRUD、`/versions`、`/diff`、`/proposals`（提交/审批/驳回）、`/impact`、`/layout`、`/export`、`/import`。
4. **前端画布接缝（`frontend/src/modules/ontology/`）**：
   - 纯 TS 画布状态机（`canvasState.ts`：默认只读、编辑草稿、拖拽个人覆盖、重置、团队布局保存、邻域聚焦、过滤、搜索、折叠展开）+ `@vue-flow/core`（含 Controls/Background）Vue 3 交互式画布组件（`OntologyCanvas.vue`）+ 共享 i18n（`locales/{zh-CN,en-US}/messages.json`）；实例知识图谱视图（`T008`）按同样分层接入 `cytoscape`。

## 架构约束检查

- 严格维持五层 DAG：`domain` 仅依赖自身；`repositories` 实现 `domain/ports/ontology.py`；`application` 仅依赖 `domain`；`interfaces` 组装与路由。
- 零业务词：`backend/src/kgovern/`、`builtins/`、`frontend/src/` 不出现具体业务词。
- 全量可见文案走 `locales/`，不硬编码。
