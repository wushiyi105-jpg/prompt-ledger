# Prompt Ledger

Prompt Ledger 是一个本机运行的提示词版本与评测工作台：把模板、变量、测试用例、输出 Schema 和评测记录放进不可变版本，发布或回滚只切换发布指针；再用自己的 OpenAI 兼容模型生成带用例证据的判断、解释和修订建议。

当前版本：`0.1.0`。这是可运行候选，不是整款商用验收；真实模型质量、真实业务效果和公网多用户鉴权未验证。

## 能做什么

- 新建提示词，保存为不可变版本；版本保留模板 SHA-256、变量、用例、输出 Schema 和修订说明。
- 模板只支持 `{{ variable }}` 占位符，不执行表达式；保存时校验变量、用例 ID、检查类型和 JSON Schema。
- 版本 diff、发布/回滚只移动发布指针，旧版本和旧发布记录保留。
- 确定性检查：`contains`、`not_contains`、`starts_with`、`json_keys`，以及输出 JSON Schema。
- 手动提供已有输出做检查，不调用模型；BYOK 真实评测会请求自己的模型，每任务最多 2 条用例。
- 确认后执行判断、解释、生成、规划四项能力；规划只使用登记的三个只读工具。
- 任务有 8 次模型调用预算、600 秒截止、120 秒租约、最多 4 次执行尝试；支持失败/暂停恢复、取消、重新确认和检查点。
- 成果可编辑生成段并保存为新修订，引用和待核实项不会被编辑覆盖；导出 JSON/Markdown。

## 启动

需要 Python 3.10+ 与 [uv](https://docs.astral.sh/uv/)。

```powershell
uv sync --extra dev
uv run prompt-ledger serve
```

打开 `http://127.0.0.1:8044`。首次使用先在 `/app/settings/ai` 填写自己的 OpenAI Chat Completions 兼容地址、模型名和 Key。

也可以直接启动 ASGI 应用：

```powershell
$env:PROMPT_LEDGER_DATA_DIR = "data"
uv run uvicorn prompt_ledger.iface.web:create_app --factory --host 127.0.0.1 --port 8044
```

## 命令

```powershell
uv run prompt-ledger doctor
uv run prompt-ledger serve --port 8044
uv run alembic upgrade head
uv run pytest -q
uv run ruff check prompt_ledger tests
```

## 数据与边界

- 默认数据目录 `./data`，SQLite 数据库 `prompt-ledger.db`，Fernet 密钥 `master.key`；可用 `PROMPT_LEDGER_DATA_DIR` 和 `PROMPT_LEDGER_DB_URL` 覆盖。
- 本机单人工作区，默认只监听 localhost；没有公网账户、租户隔离和生产鉴权。
- 只支持 OpenAI Chat Completions 兼容协议；不包含真实供应商 Key、跨供应商路由或真实模型质量认证。
- 手动输出检查只看配置的确定性条件，不代表语义质量全面达标；真实评测上限 2 条用例/任务，超出需分批。
- 发布/回滚是版本指针操作，不会自动证明线上效果。

## 开发

```powershell
uv sync --locked --extra dev
uv run ruff check prompt_ledger tests
uv run pytest -q
```

CI 在 Python 3.10/3.12 上跑 Ruff、Alembic 空库升级/回滚/再升级、pytest，以及独立 UI job：合成 OpenAI-compatible HTTP 服务 + 真实 Uvicorn + Playwright 四档截图。

## 作者

大钊 · 17382987315 · [wushiyi105-jpg](https://github.com/wushiyi105-jpg)

MIT License。
