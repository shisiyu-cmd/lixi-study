# 理析学情 · 多 Agent 通用接入插件包（Agent-First）

理析学情默认采用 **Agent 优先、API 兜底** 架构：
- **本地工作台完整保留**：出卷、防撞题体检、A3/A4 印前真页、矢量配图、PDF/Word/答题卡导出、SymPy 验算和教师复核界面全部在本地运行。
- **AI 能力直接走你选择的 Agent**：无需单独配置第三方模型 API Key，自由选择并切换 **Antigravity、Gemini、豆包工作、DeepSeek Harness、Codex、Claude Code** 或任意自定义 Agent。

## 5 步快速接入
1. 启动理析学情（默认本地地址 `http://127.0.0.1:8000`）。
2. 在工作台左侧进入 **账号与设置 → Agent 优先接入中心**。
3. 确认模式为 **Agent 优先（推荐）** 或 **仅用 Agent（0 API）**，选择你的默认 Agent。
4. 点击 **签发 Agent 令牌**，按需勾选授权学科与读写权限，复制生成的 `lxag_...` 令牌（可随时一键吊销）。
5. 按下方对应平台填入配置：

| Agent 平台 | 推荐协议 | 配置文件 / 模板 |
|---|---|---|
| **Antigravity** | MCP (stdio) + MCP Apps 侧栏工作台 + SKILL.md | `configs/antigravity-plugin/` |
| **Gemini（CLI / Agent）** | MCP (stdio / HTTP) + SKILL.md | `configs/gemini-settings.json` |
| **豆包工作（扣子 / 字节工作台）** | Streamable HTTP `/mcp` + OpenAPI 3.1 插件 | `configs/doubao-setup.md` |
| **DeepSeek Harness** | OpenAI Tools Schema (`/api/v1/agent-bridge/tools-schema`) + CLI | `configs/deepseek-harness-example.py` + `cli.py` |
| **Codex（OpenAI Codex CLI / App）** | MCP (stdio) + SKILL.md + CLI | `configs/codex-mcp.toml` |
| **Claude Code / Desktop** | MCP (stdio) + MCP Apps | `mcp_server.py` |

## 文件说明
- `mcp_server.py`：零依赖 Python 标准库 MCP stdio 桥接器，转发所有 24 个双向 MCP 协议工具到本地 `/mcp`（自动发现运行中的桌面版端口）。
- `cli.py`：零依赖 JSON CLI（`heartbeat` / `jobs` / `claim` / `submit` / `self-check` / `logs` / `grade-preview` / `drafts` / `submissions` / `mcp-call`），遇到 HTTP、JSON-RPC 或工具级 `isError` 时均返回非零退出码。
- `worker.py`：零依赖常驻自动接单消费进程（自动维持心跳在线状态、轮询待办队列、原子认领、受控拉图至临时目录、调用本机 Agent CLI 或自定义处理器、提交本地验算回写并自动清理临时图片）。示例：
  ```powershell
  python agent-bridge/worker.py --url auto --token <你的_lxag_令牌> --runner codex
  python agent-bridge/worker.py --url auto --token <你的_lxag_令牌> --exec "python my_handler.py" --once
  ```
- `skills/lixi-studio/SKILL.md`：跨 Agent 通用教学与验算规范，保证变式题通过本地 SymPy/互异/去重核验、拍卷批改严格进入 `review_needed` 待复核队列。
