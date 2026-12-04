# Build status

版本 `0.1.0`。状态：已完成包内资源、启动/迁移、变量/Schema/断言、不可变版本与回滚、BYOK 四项能力、可恢复任务、成果编辑与导出、21 个行为测试、84 页四档 UI 证据和 GitHub Actions；证据提交 `2fddeed` 的远端 CI run `47312044540` 三 job 成功。不是整款完成或验收通过。

## 当前实现

- 提示词与不可变版本：模板、变量、用例、输出 Schema、修订说明、模板 SHA-256。
- 变量仅支持 `{{ variable }}`；缺变量、非法占位符、重复用例 ID、非法检查类型、无效 Schema 均在保存时拒绝。
- 确定性检查：contains / not_contains / starts_with / json_keys + Draft 2020-12 输出 Schema。
- 发布/回滚只切换发布指针；旧版本、发布记录与评测记录保留。
- 手动提供输出检查；BYOK 真实评测每任务最多 2 条用例，超过明确拒绝而非静默跳过。
- 四项能力：判断、解释、生成、规划；规划工具为 `inspect_version`、`read_evaluations`、`read_version_diff`。
- 任务：8 次模型调用预算、600 秒截止、120 秒租约、最多 4 次执行尝试；来源版本/配置变化停任务；取消、恢复、重新确认、检查点、唯一结果。
- 成果编辑保留引用与待核实项；JSON/Markdown 导出。

## 边界

- 只支持 OpenAI Chat Completions 兼容协议；无真实供应商 Key、真实模型质量、跨供应商路由。
- 本机单人工作区，默认 localhost；没有公网账户、租户隔离、生产鉴权。
- 确定性检查不等于语义质量；发布指针不等于线上效果证明。
- 无 tag/Release、无真实用户试用、无整款验收。

## 验证

- 本地只做静态检查、空库迁移、TestClient 冒烟和真实浏览器截图；项目 pytest 正式以 GitHub Actions 为准。
- 本地空库 `upgrade → downgrade → upgrade` 通过；`uv build` 的 wheel 含 22 个模板、CSS、迁移和版本脚本。
- 本地 seed：prompt `prompt_0f7f887bd2e541`、v2 `prompt_version_90b5112e80f74b`、v1 `prompt_version_fe545f21836c45`、manual evaluation `evaluation_1e45758b41204e`、task `task_703241819acf4e`、result `result_task_703241819acf4e`、pending confirmation `confirmation_42a1384071354d`；task done、7 次模型调用、2 条实际评测。
- 本地真实 Uvicorn + 合成 OpenAI-compatible 服务 + Playwright 抓 21 页 × 四档 = 84 张；`artifacts/ui-flow.json` 84 条，bad 0（无 4xx、无横向溢出、无 pageerror）。
- CI 跑 Python 3.10/3.12 的 Ruff、Alembic 空库升级/回滚/再升级、pytest，以及独立 UI job 的合成 OpenAI-compatible HTTP 服务 + 真实 Uvicorn/Playwright。
- 远端 CI run `47311655579`（提交 `0f01889a0aa7746790ee87cc33bd2fd247db277b`）：`contracts (3.10)` 21 passed、`contracts (3.12)` 21 passed、`ui-evidence` success，抓取 84 页。

## 历史

- 交接时只有 Python AST 语法层检查；无 README、uv.lock、tests、CI、Git 初始化或远端。

