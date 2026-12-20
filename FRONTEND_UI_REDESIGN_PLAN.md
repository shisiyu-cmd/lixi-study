# 「理析学情」前端 UI 全面升级执行方案（GPT 落地执行版）

> **执行铁律（必读）**
> 1. **严禁破坏既有业务与接口契约**：不修改任何后端 API 路径/参数/鉴权头（`X-Portal` / `X-Tenant-Id`），不删除已有功能入口（AI 创新题合成、校本题库、30 天查重、AI 解答题预批改、家长周报 PDF、苏格拉底 3 阶提示、手动框选配图、去手写还原等）。
> 2. **零新增重型 UI 框架依赖**：基于现有 `React 19 + TypeScript + Tailwind CSS v4 + lucide-react + echarts + katex`，不引入 Ant Design / MUI / Chakra 等重型组件库。
> 3. **严守 `AGENTS.md` 安全与隔离规范**：不触碰 `.env`、真实 `study_diag.db` 或上传原卷；每阶段完成后必须运行 `npm run build`（`tsc -b && vite build` 零错误）。
> 4. **拒绝 AI 模板套路**：禁止紫色渐变背景、无意义发光霓虹、装饰性光斑、以及“卡片套卡片”堆叠；所有设计服务于高频扫描效率、公式可读性与家校信任感。

---

## 一、视觉方向与设计系统（Cool Precision Academic Studio · 全冷色调）

> **色板铁律**：全站禁用米黄、奶油白、暖橙、暖琥珀（`amber`/`orange` 均替换为冷靛蓝 `indigo` / 钢青蓝 `sky` / 冷灰 `slate`）。

- **3 级纯冷表面系统**：
  - 画布底色 `--bg-canvas: #F4F6F9`（极浅冷灰蓝，清爽利落）
  - 一级承载面 `--bg-surface: #FFFFFF`（纯白主卡 + `1px solid #E2E8F0` 冷灰描边 + 克制冷阴影 `0 1px 2px rgba(15,23,42,0.04)`）
  - 次级凹槽面 `--bg-subtle: #EDF1F7`（冷雾灰，替代白卡里再套带框白卡）
- **全冷系多维度语义色板**：
  - 品牌主深青：`--accent: #0F766E` / Hover `#115E59` / 柔底 `#F0FDFA` / 边线 `#99F6E4`
  - 创新 / AI 特色电光靛蓝：`--ai-accent: #4338CA` / 柔底 `#EEF2FF` / 边线 `#C7D2FE`（专用于创新题、苏格拉底提示、AI 预批改）
  - 掌握度全冷状态色：`<60%` 冷玫红 `#E11D48`/`#FFF1F2`、`60–74%` 钢青蓝 `#0284C7`/`#F0F9FF`、`≥75%` 冷翠绿 `#059669`/`#ECFDF5`
  - 四学科全冷身份色：数学钴蓝 `#2563EB`/`#EFF6FF`、物理深青 `#0F766E`/`#F0FDFA`、化学靛青 `#4F46E5`/`#EEF2FF`、生物冷翠 `#059669`/`#ECFDF5`
- **三端气质区分**：
  - **教师端（Desktop-first）**：紧凑、高信息密度精密教研台，极浅冷雪白侧栏 `#F8FAFC` + 激活左竖条 + 液态玻璃吸顶工具栏。
  - **家长端（Mobile-first H5）**：清爽白纸蓝青简报风，悬浮冷霜液态玻璃底部栏，突出「今晚 20 分钟行动卡」。
  - **学生端（Mobile-first 轻量闯关）**：移动端悬浮液态玻璃底部 5 Tab 栏（替换顶部拥挤 5 格条），顶部紧凑学习状态头。
- **冷系液态玻璃按钮（Liquid Glass，严禁花哨扫光或霓虹发光）**：
  - `variant="glass"`：通透冷霜渐变 `rgba(255,255,255,0.82)→rgba(241,245,249,0.58)` + `backdrop-filter: blur(16px) saturate(165%)` + 顶部细高光内边 `inset 0 1px 0 rgba(255,255,255,0.95)` + 轻薄冷影；
  - `variant="primary"`（深青玻璃）与 `variant="ai"`（电光靛蓝玻璃）：半透明冷色玻璃体 + 顶部高光内描边 + 轻薄冷影；按下时阻尼微沉 `scale(0.965)`，松手弹簧自然回弹；
  - `.ui-glass-bar`：用于顶栏、移动端悬浮底栏、复核粘性条与出卷底部生成栏。
- **手机系统级交互过程动画（OS-Grade Continuity Motion，非装饰性特效，严格支持 `prefers-reduced-motion: reduce` 降级）**：
  - 缓动曲线：`--ease-ios: cubic-bezier(0.32, 0.72, 0, 1)`、`--ease-spring: cubic-bezier(0.22, 1, 0.36, 1)`；
  - 7 大连续过程动画：
    1. **共享滑块跟随**：`SegmentedControl`、学科胶囊、底栏 Tab 切换时，激活玻璃滑块平滑滑向新位置（不硬切闪烁）；
    2. **双向展开/折叠（`.ui-collapse`）**：设置区收起、蓝图展开、导出菜单、苏格拉底提示逐级解锁采用 `grid-template-rows: 0fr ↔ 1fr` 平滑伸缩；
    3. **弹窗进退场 + 移动端 Bottom Sheet**：桌面端 Modal 打开/关闭均有缩放淡入淡出过程；`<640px` 移动端自动变为手机系统式底部抽屉（`translateY(100%) ↔ 0` 滑上/滑下）；
    4. **方向感切页**：学生端/家长端左右切换 Tab 或滑动时按方向轻推入场（`translateX(±14px) → 0`）；
    5. **跟手按压 + 弹性 Switch**：按压阻尼微缩与释放回弹；`Switch` 切换时白球模拟 iOS 开关轻微拉伸形变后滑至另一端；
    6. **连续进度演进**：掌握度条、五维能力条、流式识别进度条平滑插值变化；
    7. **Toast 灵动进退场**：顶部玻璃通知弹性滑入与平滑收起补位；`@media print` 禁用模糊与阴影。

---

## 二、5 阶段执行清单（建议逐阶段交付）

### Phase 1：设计 Token 与基础组件库精修
**涉及文件**：
- `frontend/src/index.css`
- `frontend/src/components/ui/controls.css`
- `frontend/src/components/ui/Button.tsx`
- `frontend/src/components/ui/FormControls.tsx`
- `frontend/src/components/ui/Surface.tsx`
- `frontend/src/components/ui/Modal.tsx`
- `frontend/src/components/ui/Feedback.tsx`
- `frontend/src/types.ts`（更新 `SUBJECT_META` 四科色板）

**核心任务**：
1. 完善全冷色精密 CSS Token（`#F4F6F9` 画布、`#FFFFFF` 主面、`#EDF1F7` 凹槽、`#0F766E` 深青、`#4338CA` AI 靛蓝）与 `.katex` 中文混排微距（`padding-inline: 0.1em`）。
2. **根治 `<Select>` 双箭头与长文本重叠 Bug**：补齐 `-webkit-appearance: none; -moz-appearance: none; appearance: none;` 并加大 `padding-right: 34px;`；修复 `input[type="date"]` 窄框裁切（`min-width: 138px; padding-inline: 8px;`）。
3. 升级 `.ui-btn` 为**冷系通透液态玻璃按钮体系**（扩展 `variant="glass" | "ai"`，实现 `backdrop-filter` 折射模糊 + 顶部细高光内边 + 按压阻尼 `scale(0.965)` 弹簧回弹，**禁止扫光/霓虹**）；升级 `SegmentedControl` 为**共享滑块连续滑动**、`Switch` 为 iOS 弹性拉伸滑行、`Modal` 支持**进退场双向过渡 + 移动端 Bottom Sheet 底部滑出/滑回**；在 `index.css`/`controls.css` 落地 `--ease-ios`、`--ease-spring`、`.ui-glass-bar`、`.ui-collapse`（`grid-template-rows` 展开折叠）与方向感 `.motion-enter`（支持 `prefers-reduced-motion: reduce` 与 `@media print` 降级），并将全站 `amber-*`/`orange-*` 统一切换为 `indigo-*`/`sky-*`。
4. 升级 `Card`（支持 `variant?: 'default' | 'subtle' | 'elevated'` 消除卡片套卡片）、`MetricTile`（图标微徽章盒 + 悬停微抬升）、`Modal`（进场缩放 + 毛玻璃背景罩）、`EmptyState`、`Skeleton`（结构化骨架变体）。

---

### Phase 2：登录页与三端导航框架重塑
**涉及文件**：
- `frontend/src/pages/AuthScreen.tsx` & `frontend/src/pages/auth.css`
- `frontend/src/pages/TeacherApp.tsx`
- `frontend/src/pages/ParentApp.tsx`
- `frontend/src/pages/StudentApp.tsx`
- `frontend/src/features/shared/Subjects.tsx`

**核心任务**：
1. **登录页**：左侧深墨青斜抛互动区增加细腻坐标纸网格、实时 $R$/$H$ 数值读数与 3 项能力微徽标；右侧角色切换升级为带图标的精致胶囊 + 移动端品牌头。
2. **教师端框架**：侧边栏改极浅冷雪白 `#F8FAFC` + 激活左侧 `3px` 深青竖条 + 底部首字头像；顶栏应用 `.ui-glass-bar` 液态玻璃吸顶 + 液态玻璃按钮；消除面包屑与 `<h1>` 双标题重复；切页包裹 `.motion-enter` 动效；移动端切页升级为可滑导航条或抽屉菜单。
3. **家长端框架**：桌面预览居中 `max-w-[520px]` 精致阅读壳；手机端底部 Tab Bar 升级为悬浮冷霜液态玻璃底栏（`.ui-glass-bar`）+ `safe-area-inset-bottom`；拍卷页增加 3 步流程指引微条。
4. **学生端框架**：移动端（`< 768px`）将顶部 5 格 `student-navigation` 改造为**悬浮液态玻璃底部 5 Tab 栏**（触控高度 `≥ 56px` + 切页 `.motion-enter` 动效），顶部欢迎区紧凑收口，首屏直接露出今日待办。
5. **学科切换器 (`Subjects.tsx`)**：按四科语义色渲染激活胶囊与图标。

---

### Phase 3：学情总览、诊断报告与数据可视化 Bento 化重塑
**涉及文件**：
- `frontend/src/pages/TeacherApp.tsx`（Dashboard 区块）
- `frontend/src/components/StudentDiagnosisView.tsx`
- `frontend/src/components/KnowledgePointWall.tsx`
- `frontend/src/components/Charts.tsx`
- `frontend/src/components/StudentPanoramaModal.tsx`

**核心任务**：
1. **教师端总览**：不对称 12 列 Bento（左 7 列班级薄弱知识墙 + 右 5 列错因分布与重点关注学生），学生表行内掌握度改为带色微进度条。
2. **个人学情诊断页**：
   - 首屏 Hero Bento 合并原本分散的 4 KPI + IRT 条（左：综合仪表面板；右：角色定制去焦虑解读/教研干预卡）；
   - **提分 ROI 优先沙盘**：升级为「优先级徽章 + 当前→目标掌握度进度条 + 预计 `+X.X 分` + 耗时 + 一键练题 CTA」，`innovation_gap_alert` 改为清晰行内提示条；
   - **五维能力切片**：升级为带迷你水平进度条的 5 格能力条（`情境创新 < 65%` 冷靛蓝/玫红警示）；
   - **多考试纵向成长档案**：涨跌箭头徽章 + 移动端卡片自适应。
3. **知识墙 (`KnowledgePointWall.tsx`)**：方框顶部 `3px` 状态色条 + 醒目百分比 + 悬停微抬升与「查看精讲 →」微提示。
4. **ECharts (`Charts.tsx`)**：自定义白底柔和 Tooltip、渐变雷达/折线、圆角水平条形、接入 `ResizeObserver` 防容器缩放变形。

---

### Phase 4：智能出卷、拍卷复核与教材知识库工作台重塑
**涉及文件**：
- `frontend/src/features/exam-studio/ExamStudioPage.tsx`、`BlueprintPicker.tsx`、`PracticeSettings.tsx`、`StudentTaskCenter.tsx`
- `frontend/src/components/ExamPaperPreview.tsx`
- `frontend/src/features/grading/UploadHub.tsx`、`SubmissionDetailReview.tsx`
- `frontend/src/components/KnowledgeLibrary.tsx` & `frontend/src/features/knowledge/*`

**核心任务**：
1. **智能出卷**：左侧参数栏分为 3 组小节 + 粘性底部主按钮「生成并派发」；右侧 `ExamPaperPreview` 顶栏将 6–8 个散落导出按钮收口为 1 个「下载 / 导出 ▾」分组菜单；A4 仿真试卷外层增加冷灰蓝工作台衬底 `#E5EBF3` 营造真实摊开纸卷质感；单题编辑胶囊不推挤题干。
2. **学生做题页 (`StudentTaskCenter.tsx`)**：精简单题顶栏徽章，苏格拉底 3 阶提示及创新题徽章全面由暖黄切换为清爽冷靛蓝（`indigo-50/200/900`），并增加编号圆点（`① 思路破冰` / `② 关键转换` / `③ 避坑核验`）。
3. **拍卷与复核**：顶栏粘性复核状态条（实时总分 + AI 预批改 + 确认入库）；左原卷桌面端粘性固定 `lg:sticky lg:top-20`；单题知识点挂载升级为带搜索过滤的分组标签器（告别 `max-h-24` 杂乱滚框）。
4. **教材知识库**：目录树增加册次图标与章节计数；精讲卡采用类教科书排版（定义竖条高亮、易错双栏辨析、例题折叠答案）。

---

### Phase 5：微动效、无障碍与双视口视觉门禁验收
1. 补齐 6 类内容状态（`Loading / Empty / Error / Partial / Success / Permission`），零 `undefined` / `NaN` 显示。
2. 全站可见 `:focus-visible` 焦点环、移动端触控热区 `≥ 40–44px`、WCAG AA 对比度、`prefers-reduced-motion: reduce` 完整兼容。
3. 硬指标校验：`npm run build` 0 错误；桌面 `1440×900` 与移动 `390×844` 均实现 **0 控制台错误、0 失败请求、0 `.katex-error`、0 横向溢出、0 双下拉箭头、0 文字裁切**。
