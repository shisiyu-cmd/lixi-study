# 理析学情 macOS 桌面版（原生 Swift + WKWebView）

## 安装与首次打开

1. 从 [GitHub Latest Release](https://github.com/shisiyu-cmd/lixi-study/releases/latest) 下载对应架构的安装镜像（Apple Silicon M1–M4 请选择 `LixiStudy-*-macOS-arm64.dmg`）。
2. 双击打开 `.dmg`，将「理析学情.app」拖入 `Applications`（应用程序）文件夹。
3. 由于源码可用构建版本采用临时签名（Ad-hoc），**首次打开**如遇 macOS Gatekeeper 提示「无法验证开发者」或「已损坏」：
   - 方式一：在「应用程序」中右键点击「理析学情」→「打开」→ 再次确认打开；或在「系统设置 → 隐私与安全性」底部点击「仍要打开」。
   - 方式二：在终端执行一次解除隔离属性：
     ```bash
     xattr -dr com.apple.quarantine "/Applications/理析学情.app"
     ```
4. 打开后无需安装 Python、Node.js 或命令行环境，内置全部 252 节点知识库、1,480+ 原创结构化母题、201 套创新题与 11 份离线网络题包。

## 版本升级

1. 升级前建议先备份本机数据目录：`~/Library/Application Support/LixiStudy/`。
2. 完全退出正在运行的旧版「理析学情」（`⌘Q`）。
3. 从 [GitHub Latest Release](https://github.com/shisiyu-cmd/lixi-study/releases/latest) 下载新版 `.dmg`，打开并将新版「理析学情.app」拖入「应用程序」选择替换即可（本机数据库会在首次启动新版时自动留存升级快照）。

## 数据目录、安全与备份

- 个人数据默认位于：`~/Library/Application Support/LixiStudy/`
  - `data/study_diag.db`：本机 SQLite 数据库（升级结构前自动在 `backups/` 生成完整性快照）
  - `uploads/`：本机保存的拍卷原图
  - `session.key`：本机随机签名密钥（`0600` 仅当前用户可读，不进入备份包）
  - `recognition.env`：可选本机视觉/大模型配置文件（与 `backend/.env.example` 字段一致，支持 9 家主流供应商）
- 服务仅绑定 `127.0.0.1`（优先端口 `18647`，占用自动避让），并通过应用私有 `WKWebsiteDataStore` 的 `HttpOnly; SameSite=Strict` 会话 Cookie 鉴权，本机普通浏览器直接访问会返回 `403`。
- 退出窗口或按 `⌘Q` 时自动触发未保存检查，确认退出后立即同步关闭本机后台服务。
- 独立测试或隔离数据目录可在启动前设置环境变量 `LIXI_DESKTOP_HOME=/tmp/lixi-test`。

## 在 macOS 上从源码自行构建

要求：macOS 12+、Xcode Command Line Tools（`xcode-select --install`）、Node.js 20+、Python 3.10+。

```bash
python3 desktop-macos/build.py
```

构建脚本会自动下载经 SHA-256 校验的可迁移 CPython 3.13 运行时、安装后端依赖、构建桌面版前端、生成 `AppIcon.icns`、使用 `swiftc` 编译原生壳、执行离线 API/Cookie/题库自检，并在 `output/desktop-macos/` 输出 `.app` 与 `.dmg`。
