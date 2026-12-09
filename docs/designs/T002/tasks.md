# T002 Tasks（TDD 竖切推进）

1. **工程依赖与分层骨架**：更新 `backend/pyproject.toml`（加入 `fastapi`、`pydantic`、`pyyaml`、`python-multipart`、`uvicorn`），创建 `backend/src/kgovern/` 五层包结构与 `locales/`。
2. **竖切 1 — 内置三模块与模块引擎**：先写失败测试（加载 `builtins/{core,annotation,metadata}`、DAG 无环/有环拒载、字段与 48563 逐项比对、最小用户模块零改核心加载与 JSON Schema 生成），再实现 `builtins/*/module.yaml` 与 `domain/modules/`。
3. **竖切 2 — 原始数据 CAS 受管能力**：先写失败测试（上传、按 ID 查询、SHA-256 校验、禁止原地修改、覆盖上传留历史版本、软删除与留痕），再实现 `LocalCasBlobStore`、`RawDataService` 与 FastAPI 路由。
4. **竖切 3 — 48563 校验器与数据集导出**：先写失败测试（附录 A/B 官方样例通过、缺失 M 项与越界报错、`id` 条件必填 `C` 回归、导出 JSON + 校验报告），再实现 `Gb48563Validator`、`DatasetService` 与 FastAPI 导出路由。
5. **竖切 4 — 架构不变量与 i18n 回归测试**：编写 AST 五层反向依赖扫描、核心零业务词扫描、零改代码新增第三语种测试，跑全量 pytest 验证通过。
