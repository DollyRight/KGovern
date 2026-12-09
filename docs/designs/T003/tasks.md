# T003 Tasks（TDD 竖切）

1. **竖切 1 — 领域模型、版本对比与影响分析**：先写失败测试（CRUD 模型、4.2a 版本分级、四组 diff、4.4b 影响分析与不合规事实检出），再实现 `domain/models/ontology.py`、`domain/ontology/diff.py`、`domain/ontology/impact.py`。
2. **竖切 2 — RDF 导入导出与 SVG/PNG/CSV 导出**：先写失败测试（Turtle 导入→导出图同构、RDF/XML 与 JSON-LD `rdflib` 解析通过、SKOS 传递闭包物化、SVG/PNG/CSV 校验），再实现 `domain/ontology/codec.py`。
3. **竖切 3 — 仓储端口与本体应用服务**：先写失败测试（CRUD + 历史版本可读可导 + 提案审批流 + 布局保存不升版 + 外部导入），再实现 `domain/ports/ontology.py`、`repositories/memory/ontology_repo.py`、`application/ontology/management.py`。
4. **竖切 4 — FastAPI 薄路由与集成测试**：暴露 `/api/ontologies/...` 路由并编写 `backend/tests/integration/test_ontology_api.py`。
5. **竖切 5 — Vue 3 + Vue Flow 交互式画布、i18n 与前端自动化验证**：安装 `@vue-flow/core`、`@vue-flow/controls`、`@vue-flow/background`，补充 `locales/` 键，实现 `frontend/src/modules/ontology/{canvasState.ts,OntologyCanvas.vue}`，编写前端状态机自动化测试并通过 `vue-tsc`、`vite build` 与全量 `pytest`。
