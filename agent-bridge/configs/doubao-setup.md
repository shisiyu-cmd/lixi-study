# 豆包工作（扣子 / 字节工作台）接入理析学情指南

理析学情同时提供 **Streamable HTTP MCP** 和 **OpenAPI 3.1 插件** 两种无 SDK 接入方式，任选其一即可，无需再给理析配置云模型 API Key：

## 方式一：通过 Streamable HTTP MCP 接入（推荐）
1. 在理析学情工作台进入 **账号与设置 → Agent 优先接入中心**，选择「豆包工作」并签发一枚授权令牌（`lxag_...`）。
2. 在豆包工作 / 扣子中新增 **MCP 工具（HTTP / Streamable HTTP）**：
   - **服务地址**：`http://127.0.0.1:8000/mcp`（若云端豆包需访问本机，可通过内网穿透 / Cloudflare Tunnel 映射为 HTTPS 地址）
   - **认证请求头**：`Authorization: Bearer <你的 lxag_... 令牌>`
3. 启用后即可直接调用 `lixi_list_jobs`、`lixi_claim_job`、`lixi_submit_variant`、`lixi_submit_grading`、`lixi_create_draft` 等全部工具。

## 方式二：导入 OpenAPI 3.1 插件
1. 访问或下载：`http://127.0.0.1:8000/api/v1/agent-bridge/openapi-plugin.json`。
2. 在豆包工作 / 扣子插件管理中选择「通过 OpenAPI JSON 导入」，认证方式选择 **Bearer Token** 并填入 `lxag_...` 令牌。
3. 可将 `agent-bridge/skills/lixi-studio/SKILL.md` 中的教学规范粘贴为智能体系统提示词，确保变式验算和拍卷待复核规范一致。
