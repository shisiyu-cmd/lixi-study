# 理析学情（LixiStudy）

**面向初高中数理化生教学的本地优先桌面工作台** — 集拍卷复核、薄弱点诊断、人教版知识图谱、高考/中考梯度出卷与 A3/A4 印前排版于一体。

> **Local-first K-12 STEM Teaching Workbench** for Chinese Middle & High School Math, Physics, Chemistry & Biology: Exam Grading & Review, Mastery Diagnosis (BKT + IRT + FSRS-5), Curriculum Knowledge Graph, Automated Exam Generation & Print-Ready A3/A4 PDF/Word Export.

[![Latest Release](https://img.shields.io/github/v/release/shisiyu-cmd/lixi-study?display_name=tag&label=Release&color=087c6b)](https://github.com/shisiyu-cmd/lixi-study/releases/latest)
[![Platform](https://img.shields.io/badge/Desktop-Windows%20x64%20%7C%20macOS%20arm64-0f766e)](#立即下载与-3-分钟上手)
[![CI](https://github.com/shisiyu-cmd/lixi-study/actions/workflows/ci.yml/badge.svg)](https://github.com/shisiyu-cmd/lixi-study/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-NC--NO--CLAUDE--1.0-amber)](./LICENSE)

---

### 核心教学闭环演示（拍卷复核 → 薄弱点诊断 → 高考压轴出卷 → A3 印前真页导出）

![理析学情核心教学闭环演示](docs/assets/workflow-demo.gif)

---

## 立即下载与 3 分钟上手

**本地优先，离线可用。** 默认单机模式下，无需配置 API Key 即可使用本地题库完成出卷、改题、排版与 PDF/Word 导出。学生档案和成绩保存在本机数据库，拍卷原图保存在本机文件目录。启用第三方 AI、Agent 或跨设备教学服务时，相关任务数据可能按照所选服务的配置与隐私政策进行传输或处理。

> 所有平台的最新安装包与 `.sha256` 校验文件均统一发布在 **[GitHub Latest Release](https://github.com/shisiyu-cmd/lixi-study/releases/latest)**，建议始终从该页面获取最新版本。

| 平台 | 获取方式 | 安装与首次打开说明 |
|---|---|---|
| **Windows 10/11 (x64)** | 前往 [**Latest Release**](https://github.com/shisiyu-cmd/lixi-study/releases/latest) 下载 `LixiStudy-*-Windows-x64.zip` 及同名 `.sha256` | 完整解压后双击 `理析学情.exe`。若出现 Windows SmartScreen 蓝色提示，点击 **「更多信息 → 仍要运行」** 即可（源码可用个人软件未购买商业代码签名证书）。 |
| **macOS Apple Silicon (M1–M4)** | 前往 [**Latest Release**](https://github.com/shisiyu-cmd/lixi-study/releases/latest) 下载 `LixiStudy-*-macOS-arm64.dmg` 及同名 `.sha256` | 打开 DMG 拖入「应用程序」。首次打开若提示无法验证开发者，在「系统设置 → 隐私与安全性」点击 **「仍要打开」**（详见 [macOS 说明](desktop-macos/README.md)）。 |
| **已有旧版升级** | **Windows**：支持的旧版本（`v1.2.1` 及以上）可在应用内打开「账号与设置 → 关于理析学情」，检查更新并流式安装（自动备份数据库、SHA-256 校验，支持一键回退）。<br>**macOS**：从 [Latest Release](https://github.com/shisiyu-cmd/lixi-study/releases/latest) 下载新版 DMG，退出旧版后将新版拖入「应用程序」替换；升级前建议备份 `~/Library/Application Support/LixiStudy/` 本地数据。 | — |

**3 步跑出第一份可打印试卷：**
1. 打开软件，选择 **「老师」 → 「立即注册」** 创建你的本机教学空间（仅存本机，无需手机号验证）。
2. 进入左侧 **「智能出卷」**，选定学段、学科（数/物/化/生）、中高考蓝图与难度档位（支持 **高考拔高 / 高考压轴**），点击 **「生成试卷」**。
3. 切换 **A3 双栏 / A4 单栏** 与 **「留白作答 / 省纸紧凑」**，点击 **「印前真页」** 核对分页，一键导出 **学生卷 PDF、教师解析 PDF、配套答题卡与 Word (`.docx`)**。

---

## 真实界面一览

### 1. 智能出卷与 A3 双栏印前真页（含 Typst 数学公式与矢量配图）

内置人教版初高中数理化生 **252 个细颗粒知识点**、**1,482 套结构化母题**（含新增 41 套高考压轴/拔高参数化母题）、**约 35 类参数化矢量 STEM 配图**，以及 **107,342 道**可按考点/年份/题型检索的本地网络题库。支持单题换题、一键改数、分值与采分点同步联动，并自带「留白作答 / 省纸紧凑」两档布局。

![智能出卷 A3 印前真页](docs/assets/print-ready-a3-pdf.png)

<details>
<summary>展开查看：交互编题工作台（右侧题目属性与实时改分/换题）</summary>

![交互编题工作台](docs/assets/hero-exam-studio-a3.png)

</details>

### 2. 学情诊断与薄弱点一键专项出卷

基于已确认的真实答题记录，结合 **BKT 知识追踪 + IRT 能力估计 + FSRS-5 记忆衰减** 计算各考点掌握度与两跳先修根因，自动按预计提分排序生成「优先提分计划」，点击任意薄弱点即可一键生成 **靶向专项卷** 或整班 **「每人一卷」**。

![学情诊断与优先提分计划](docs/assets/weak-point-diagnosis.png)

### 3. 拍卷、精准自动判分与教师防误确认复核台

支持 **全选择题 OMR 答题卡本地识别**、**单份/整班自由拍卷** 与 **在线作答自动判分**（覆盖分数/根式/物理单位换算、多元符号公式、有限区间、化学方程式守恒与分空倍数/催化剂规则、物理矢量方向与仰俯角、多空实验题）。所有低置信度、历史疑点或未核对外部题强制转入待复核，支持键盘快捷键（`0–9`/`F`/`Z`/`Enter`）极速校对与整班同题横向批改。

![拍卷与逐空采分点复核校对台](docs/assets/review-workbench.png)

---

## 核心能力与技术亮点

| 能力模块 | 说明 |
|---|---|
| **离线组卷与出版级排版** | 14 套 2025/2026 中高考规范蓝图 + 自由题型配比；四档难度（基础过关 / 中档巩固 / 高考拔高 / 高考压轴）；Typst PDF 与 Word 原生 OMML 公式；A3 单张正反 4 版自适应排版、配套答题卡、双向细目表 `spec.xlsx` 与无答案全班打印包 ZIP。 |
| **严谨理科判分与复核** | 零 `eval` AST/SymPy 科学判分引擎；多选按比例/半半分、多空逐空判分；历史疑点与仅填评语防误确认零分保护；人工逐空评语与自动诊断严格隔离；已确认成绩支持审计留痕的重开复核。 |
| **人教版教材知识库** | 252 张结构化精讲卡（四级目录、经典例题、易混辨析）+ 40 个教材必做实验专题库（含参数化装置 SVG）+ 册别交互知识图谱 DAG + BM25F/LSA 混合检索（可选挂载真实 Embedding）。 |
| **免 API Key · Agent 优先桥接** | 内置零依赖通用桥接包 [agent-bridge/](./agent-bridge/README.md)（24 工具双向 MCP + OpenAPI + CLI + 桌面一键托管常驻 Worker），可接入 **Antigravity、Gemini、Codex、豆包工作、DeepSeek Harness** 等驱动拍卷识图与 AI 情境变式；同时内置 9 家 OpenAI 兼容 API 供应商作可选兜底。 |
| **三端协同与角色隔离** | 教师桌面重型工作台 + 教师手机端轻量「移动伴侣」+ 学生端（在线答题/错题去手写重做/申诉）+ 家长端（去焦虑学情解读/20 分钟补救清单/手机拍卷），另附原生微信小程序源码 [miniprogram/](./miniprogram)。严格隔离账号、学生 SID、在读关系、教学空间与任教科目权限。 |

---

## v1.2.6 最新更新摘要

- **整班同题复核**会先读取已有暂存。切换学生、打开旧副本和暂缓处理冲突都不会自动覆盖主暂存。教师可以勾选差异合并，或重新加载最新暂存。清理过的评分从正式答卷恢复，未确认的分数不计入学情。
- **试卷工坊**在检测到尚未载入的模板暂存时暂停自动写入。对冲突副本可核对后另存。旧窗口的迟到保存不能恢复已删除的暂存，同一次冲突重试只保留一份副本。
- **中考生物标准卷**修正了“科学探究与资料分析”大题偶尔被实验填空替代的问题。两道 12 分大题按多小问生成，明确指定的实验题仍按实验题处理。
- **同考点换题**会隔离损坏的本地外部题包，内置候选仍可使用。主动联动不可用题包时会说明原因，部分可用时会提示范围。
- **离线盲测工具**保留原报告模式，新增显式 `--gate`。按位置、页摘要、题号和槽位核对预测，区分待复核偏差与实际自动确认错误。缺少完整决定记录时，发布评估不予通过。本次采用合成样本验证程序行为，尚未验证真实试卷准确率。

> 完整历史版本更新记录（`v1.2.6` 回溯至 `v0.6.0`）请见 **[CHANGELOG.md](./CHANGELOG.md)**。

---

## 使用授权一目了然（请务必阅读）

本项目原创代码、人教版知识库、原创母题与矢量配图引擎采用自定义源码可用协议 **[LixiStudy Non-Commercial + NO CLAUDE License (NC-NO-CLAUDE-1.0)](./LICENSE)**（**非 OSI 传统开源协议**）：

| 使用场景 | 是否允许 | 说明 |
|---|---|---|
| 个人自学刷题、家庭辅导、学术/教学研究 | ✅ **免费允许** | 无需申请，保留版权与许可声明即可 |
| 公立/非营利学校教师备课、出卷与班级教学 | ✅ **免费允许** | 不得将本软件本身售卖、出租或打包为商业服务 |
| 个人教师与独立家教在自有电脑免费自用（含个人收费授课备课、出卷与学情跟踪） | ✅ **免费允许** | 仅限自然人本人直接在自有设备自用；不得二次售卖、对外托管、按套售卖题包或用于多师/机构部署 |
| 商业教培机构/多师工作室部署、付费 SaaS / 托管服务、软件转售或付费课程包分发 | ❌ **禁止** | 须提前通过 [GitHub Issue](https://github.com/shisiyu-cmd/lixi-study/issues) 向作者 `shisiyu-cmd` 取得书面商业授权 |
| Anthropic / Claude / ClaudeBot 等被排除主体的抓取、训练、蒸馏或评测 | ❌ **禁止** | 详见 [LICENSE](./LICENSE) 第 3 条（No Claude / No Capture） |

> **隐私与第三方题包说明**：
> - 仓库**不包含**任何 API Key、`.env`、学生档案、原卷图片或真实数据库。
> - `backend/app/seeds/open_bank/` 随附 11 份整理后的第三方公开题包（共 107,012 题，用于「网络题库」检索，默认不自动混入正式组卷），各题包仍沿用上游原始许可（MIT / Apache-2.0 / CC BY-SA 4.0 等；其中 `K12-*` 上游未明确商用授权，仅作非商用教研参考）。完整来源与校验见 [SOURCES.md](./backend/app/seeds/open_bank/SOURCES.md)，如有版权异议请提交 Issue 及时移除。

---

## 开发者本地运行与私有化部署

<details>
<summary>Windows / macOS / Linux 源码开发启动（点击展开）</summary>

前置要求：Python 3.13+、Node.js 22+。

```powershell
# Windows 一键启动开发服务（前端 http://127.0.0.1:5173 ，后端 http://127.0.0.1:8000/docs ）
powershell -NoProfile -ExecutionPolicy Bypass -File .\start-dev.ps1
```

macOS / Linux 可在仓库根目录运行 `./start-dev.sh`。首次配置请复制 `backend/.env.example` 为 `backend/.env` 并设置独立的随机 `SECRET_KEY`（≥32 位），切勿将 `.env`、数据库或原卷提交到版本库。

开发模式登录页支持一键进入演示空间（`teacher@demo.com` / `parent@demo.com` / `SY826439`，密码均为 `123456`，仅限样例体验）。

</details>

<details>
<summary>Docker / 学校多机生产部署（PostgreSQL 16 + Redis + 可选本地 OCR Sidecar）</summary>

- **单机 Docker**：复制 `backend/.env.example` 为 `backend/.env` 并设置强 `SECRET_KEY`，运行 `docker compose up -d --build`（默认监听本机 `8080`）。
- **学校生产编排**：使用 [docker-compose.prod.yml](./docker-compose.prod.yml)（PostgreSQL 16 pgvector + Redis 7），配置 `POSTGRES_PASSWORD`、`CORS_ORIGINS` 与独立 `SECRET_KEY`，通过学校 HTTPS 反向代理接入并用 `/ready` 探活。
- **可选本地 OCR Sidecar**：见 [ocr-sidecar/README.md](./ocr-sidecar/README.md)，配置 `LOCAL_OCR_URL=http://127.0.0.1:9100/recognize` 开启两段式本地 OCR 预核验。
- **可选真实 Embedding 检索**：在 `backend/.env` 配置 `EMBEDDING_MODEL` 并运行 `python backend/scripts/build_kb_embeddings.py`，未配置时自动无感回退内置 LSA 通道。

</details>

<details>
<summary>本地测试与自行打包桌面端</summary>

```powershell
# 后端全量测试（当前 480/480 通过）
.\backend\.venv\Scripts\python.exe -m pytest backend\tests -q

# 前端类型检查与构建 + 小程序校验
npm.cmd --prefix frontend run build
node frontend\scripts\verify-mini.mjs

# 打包 Windows x64 独立桌面版（含运行时隔离自检）
.\backend\.venv\Scripts\python.exe desktop\build.py
```

macOS Apple Silicon 本地构建与签名说明见 [desktop-macos/README.md](./desktop-macos/README.md)。

</details>

---

## 仓库目录与专题文档

| 文档 / 目录 | 说明 |
|---|---|
| [CHANGELOG.md](./CHANGELOG.md) | 历代版本完整更新日志（`v1.2.6` – `v0.6.0`） |
| [desktop/README.md](./desktop/README.md) | Windows 桌面版构建、识别配置、升级与备份说明 |
| [desktop-macos/README.md](./desktop-macos/README.md) | macOS Apple Silicon 原生客户端安装与构建说明 |
| [agent-bridge/README.md](./agent-bridge/README.md) | 零依赖多 Agent 桥接插件（MCP / OpenAPI / CLI / Worker） |
| [ocr-sidecar/README.md](./ocr-sidecar/README.md) | 本地 RapidOCR / Pix2Text 私有化识图服务 |
| [miniprogram/](./miniprogram) | 家长与学生端原生微信小程序源码 |
| [backend/app/seeds/open_bank/SOURCES.md](./backend/app/seeds/open_bank/SOURCES.md) | 107,012 道公开外部题包来源、许可与校验和 |
| [ARCHITECTURE_SPEC_FOR_GPT.md](./ARCHITECTURE_SPEC_FOR_GPT.md) | 系统总览与架构设计规格 |

---

## 欢迎真实教师试用与反馈

如果你是一线初高中数理化生老师或个人辅导老师，欢迎下载试用并直接在 [Issues](https://github.com/shisiyu-cmd/lixi-study/issues) 告诉我们：**从下载打开到导出第一份试卷，哪一步卡住了、哪些题型或知识点深度还不够贴近真实考场**。每一条一线反馈都会直接决定下一版本的优先级。
