# T001 Tasks

1. **准备 TerminusDB 社区版运行环境**：获取 `terminusdb/terminusdb-server` 镜像，确认版本与容器内 `terminusdb` CLI 可用子命令。
2. **编写门禁①②③自动化 pytest 套件**：实现 `backend/tests/poc_t001/test_terminusdb_gates.py`，覆盖存查两跳、3 版时间旅行、整库导出含历史空库还原及标准 Turtle 校验。
3. **编写一键可重复执行入口**：实现 `backend/scripts/poc_t001/run_poc.py`，输出结构化门禁日志与汇总结果。
4. **实测并撰写选型结论**：运行 PoC 套件并落盘 `docs/designs/T001/poc-report.md`；如任一门禁失败则追加 TuGraph 实测对比。
