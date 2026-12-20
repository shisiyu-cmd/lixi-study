# 理析学情 · 下一阶段深度重构与商业级打磨执行方案（V2.0 / GPT 执行版）

> **致执行者（GPT）**：本项目已具备完整可运行的商业骨架（详见 `README.md` 与 `ARCHITECTURE_SPEC_FOR_GPT.md`），当前 **后端 34/34 单测通过**、**前端 `tsc -b && vite build` 零错误**。
> 但从**真实一线教师、家教与学生的使用标准**审视，项目在**前端视觉质感与交互精细度、中高考真题命题深度、人教版知识库厚度、出版级试卷/答题卡排版、考场级阅卷精度**五个维度仍远远不够。
> **核心铁律**：严禁推倒重写现有账号/SID/RBAC/数据库基线；严禁破坏现有 34 项单测；所有改动必须在**隔离测试库 + 真实浏览器（桌面 `1440×900` 与移动 `390×844`）+ 实际打开导出的 PDF/Word/Excel 文件**中逐项验收。

---

## 一、 当前仓库基线与核心病灶诊断（先读清现状，拒绝盲改）

### 1.1 已交付基线（必须保留且零回归）
- **账号与权限底座**：`SID` 终身档案、学生独立/`SID+6位学习码`双登录、最多 4 家长、重复建档合并、跨空间分科共享、软归档/升年级/班码审批、15 天注销冷静期、租户排名合规开关、严格服务端 RBAC（`backend/app/api/deps.py`, `learning.py`, `roster.py`）。
- **知识库基线**：252 个 2024–2026 人教版数理化生原子知识点 + 252 张蒸馏精讲卡 + BM25F/LSA 混合检索（`backend/app/seeds/knowledge_graph.py`, `pep_2025_expansion.py`, `pep_distilled_cards.json`, `services/catalog.py`）。
- **引擎基线**：
  - 判断引擎：本地 OMR 双阈值+双峰聚类、SymPy 多项式/区间/多变量符号公式判分、Pint 单位归一、化学原子电荷守恒、四重置信度交叉核验、可插拔本地 OCR 桥接（`services/grading.py`, `omr.py`, `grading_audit.py`, `ocr_bridge.py`）。
  - 分析引擎：45 天半衰期掌握度、BKT + IRT-2PL、FSRS-5 遗忘曲线、2 跳先修根因、四维能力切片、三端差异化叙事报告、四科全景（`services/diagnosis/engine.py`, `cognitive.py`, `fsrs.py`）。
  - 出卷引擎：14 套 2025/2026 中高考蓝图与模块配比算法、OR-Tools 控难、71 节点多步模板、144 节点参数化 SVG 图、多学科零 `eval` 科学验算沙箱（3 次报错重写）、Typst A4 PDF + Word OMML 导出（`services/tiered_bank.py`, `tiered_bank_extra.py`, `variants.py`, `ai_variant.py`, `diagrams.py`, `typeset.py`）。

### 1.2 必须根治的 5 大结构性病灶（为什么用户觉得“还远远不够、前端太丑”）
1. **前端巨石文件 + 两代样式体系混战（最致命体感问题）**：
   - `frontend/src/components/Practice.tsx`（1763 行）、`ExamUploadAndReview.tsx`（1011 行）、`Workbench.tsx`（940 行）、`Workspace.tsx`（625 行）内部仍混杂大量早期原型留下的 `.panel` / `.flow` / `.line` / 裸 `<select>` / `<small>` / 无样式 `<input>`，导致在「作业跟踪」「试卷工坊」「学生错题本」「拍卷与复核」之间切换时画风剧烈割裂、排版粗糙、缺乏商业产品精致感。
   - **缺乏交互式商业组卷体验**：当前「智能出卷」仍是“填表→盲抽整卷→只能整体重来”，无法像学科网/组卷网那样**在仿真试卷上直接对单题点「换一题」「改分值」「切换 AI 变式」「拖拽调序」「加减题」并实时刷新右侧双向细目表与难度曲线**。
2. **题目形态仍停留在“单步单空数值练习册”，离真实中高考卷有明显代差**：
   - 252 个节点中仍有 **181 个节点**缺少真正的多步中档/压轴母题；
   - 缺乏中国中高考最核心的 **3 类真实题型**：
     - **真多选题**（4 选 2 或 4 选 3，支持“全部选对得 6 分，部分选对得部分分，有错选得 0 分”）；
     - **一题多空实验探究题**（如物理读数+电路误差+图像斜率、化学流程+离子方程式+pH 调节、生物实验变量+对照结果+专业术语填空，`(1)___ (2)___ (3)___` 逐空独立判分）；
     - **多小问梯度解答压轴题**（`(1)` 基础保底问 + `(2)` 综合推理问 + `(3)` 拔高证明/新定义探究问，每小问独立配分与采分点）。
   - 配图未与题干参数 100% 绑定，部分纯代数题仍可能误配无关通用图，几何/电路/有机结构图的字母标注未随题目动态生成。
3. **人教版知识库厚度不足（像“提纲目录”，不像“名师教研宝典”）**：
   - 缺少真正的**「册 → 章 → 节 → 微知识点」四级教材结构**；
   - 缺少每个知识点配套的 **2–3 道经典例题精讲（含思路点拨、一题多解与二级结论推导）**、**易混概念对比辨析表**与**初高中教材必做实验专题库**；
   - 语义检索仍靠本地 Char-SVD 近似，未接入真实中文向量 Embedding（如 `text-embedding-v3` / `bge-small-zh`）；先修知识图谱仍是静态卡片堆叠，不能像画布一样缩放、点击高亮前置链。
4. **考试出版级排版与答题卡尚未覆盖学校真实考场刚需**：
   - 缺少中国中学最常用的 **A3 双栏骑马钉试卷排版**（左右两栏、跨栏大题自动通栏、骑缝装订线）；
   - 缺少**全功能中高考标准答题卡 PDF**（目前 OMR 仅支持 20 题单选圆圈，缺少准考证号填涂区、多选填涂区、填空横线区、主观解答题带题号与扫描边界框的完整答题卡）；
   - 缺少**双向细目表 Excel（`.xlsx`）导出**（教研组审卷必备）。
5. **阅卷流水线与代码工程健康度不足**：
   - 自由拍卷仍是整页一次性塞给 VLM，长卷/密题易漏题、框不准；缺乏「Stage 1 本地版面切题 → Stage 2 单题并发 VLM 精判」两段式管线；
   - 缺少**整班同题横向平铺复核台**（整班 50 人的第 15 题同屏平铺快审）；
   - 缺少开箱即用的 `ocr-sidecar/` 本地 OCR/公式识别容器；后端 `v3.py`（988 行）和 `routes.py`（821 行）过于臃肿。

---

## 二、 五大核心升级战场详细设计规范

### 战场一：前端设计系统彻底重构与巨石组件拆解（最高视觉优先级）

#### 1.1 统一 UI 原语组件库（彻底消灭样式割裂）
新建 `frontend/src/components/ui/` 目录，封装并强制全站替换所有旧 `.panel`/`.flow`/`.line`/裸表单控件：
- `Button.tsx`：统一 4 档变体（`primary` 深青 `#0F766E` / `secondary` 描边白底 / `ghost` 透明悬停 / `danger` 警示红）× 3 档尺寸（`sm 30px` / `md 36px` / `lg 42px`），内置 loading spinner，禁用态统一 `opacity-50 cursor-not-allowed`。
- `FormControls.tsx`：`Input`、`Select`（统一自定义箭头与 36px 高度）、`Textarea`、`Switch`、`SegmentedControl`（分段切换器，替代所有杂乱胶囊按钮）。
- `Surface.tsx`：`Card`（严格禁止卡片内套卡片超过 1 层，内部层次改用细分隔线 `divide-y divide-slate-100` 与留白）、`SectionHeader`、`MetricTile`（等宽数字 `tabular-nums` + 趋势徽标）。
- `Feedback.tsx`：全站 `ToastProvider`（右上角自动消失轻提示，彻底取代页面里突兀的绿色 `.note` 提示条）、`Skeleton` 骨架屏（替代生硬的“加载中…”纯文本）、`EmptyState`（带图标、原因说明与唯一主行动按钮）、`ConfirmDialog`。
- `index.css` 瘦身：清理所有遗留 `.panel`/`.flow`/`.line`/`.tabset`/`.note` 全局覆盖规则，只保留设计变量、打印规则、`@keyframes` 与 `.exam-paper-sheet` 仿真卷纸张排版规则。

#### 1.2 拆解巨石文件并重做核心工作台交互
1. **拆解 `Practice.tsx`（1763 行）→ `frontend/src/features/exam-studio/`**：
   - `ExamStudioPage.tsx`：**商业级双栏组卷工作台（对标组卷网/学科网，但深度融合本校学情）**：
     - 左侧固定宽控制抽屉（`340px`，可折叠）：
       - 步 1：快速切换「官方中高考蓝图（14+ 套）」或「自由题型配比（单选/多选/填空/实验/解答）」；
       - 步 2：选对象（单人靶向 / 整班同卷 / A-B-C 分层 / 千人千面）、教材防超纲册别、目标难度滑块、开关「L2 AI 深度改数+科学沙箱验算」；
       - 步 3：底部实时**「试卷健康度仪表」**（实时显示模块权重达标度、预计平均得分率、含配图题数、总分核对）。
     - 右侧主画布：**可编辑仿真 A4 / A3 双栏试卷预览器 (`EditableExamCanvas.tsx`)**：
       - **单题悬浮操作条**（鼠标移至任意题目右上角浮现，打印与学生预览态自动隐藏）：
         - `换一题`（同知识点同难度即刻换新变式）；
         - `↑ / ↓` 或拖拽手柄调整题序；
         - `改分值`（行内数字微调并自动重算大题与卷面总分）；
         - `升/降难度`（基础 ↔ 中档 ↔ 压轴即时重抽）；
         - `AI 情境改数`（单题触发多学科科学验算沙箱改编）；
         - `删除` / 大题末尾 `+ 从知识库挑题插入`。
       - 顶部视图切换：`A4 仿真学生卷` ｜ `A3 双栏预览` ｜ `教师解析与采分点` ｜ `双向细目表与难度曲线` ｜ `答题卡预览`。
       - 顶部导出栏：`导出学生 PDF (A4/A3)`、`导出教师解析 PDF`、`导出 Word (.docx)`、`导出答题卡 PDF`、`导出细目表 Excel`。
   - 独立拆出 `MistakeBook.tsx`（按人教版册别→章→节折叠归类的错题本 + 左侧原卷去手写对照/右侧重做作答分屏）、`StudentTaskCenter.tsx`（含多选题复选框、一题多空分框输入、解答题拍照核对采分点）、`AccountCenter.tsx`。
2. **拆解 `ExamUploadAndReview.tsx`（1011 行）→ `frontend/src/features/grading/`**：
   - `UploadHub.tsx`：统一入口标签页（`单份自由拍卷` / `整班自由卷并发批扫` / `整班 OMR 答题卡回扫`），统一拖拽上传区、实时进度条与同卷母版复用标识。
   - `CrossStudentQuestionReview.tsx`（**新增：整班同题横向平铺极速复核台**）：
     - 选定一场整班考试 → 顶部横向题号胶囊（红点标出低置信度/申诉/四重核验异常题数）→ 主区**横向平铺该题全班待核学生切图卡片**；
     - 支持**图片滚轮缩放/旋转/一键切换去手写原图** + **Canvas 原图叠加采分点绿/黄/红框** + **键盘 `0-9` 改分、`Enter` 确认并自动滚动至下一张异常卡片**。
   - `SubmissionDetailReview.tsx`：单份试卷精审台（左栏原卷缩放查看器 + 右栏结构化题卡）。
3. **精修其余全站页面细节**：
   - `TeacherApp.tsx`：顶部统一面包屑与全局快捷操作；看板 KPI 卡、薄弱点方框墙、热力矩阵、学生汇总表统一圆角（`rounded-xl`）、统一间距（`gap-4`）、统一表头样式与 hover 反馈。
   - `Workbench.tsx`（试卷工坊）& `Workspace.tsx`（作业跟踪与班级工具）：全面迁移至新 `ui/` 原语，消除所有粗糙原生表格与表单样式。
   - `ParentApp.tsx`（家长 H5）& `StudentApp.tsx`（学生端）：补齐移动端安全区、手势滑动切换、清晰的加载骨架屏与通关动效（`prefers-reduced-motion` 兼容）。

---

### 战场二：中高考真题级结构化母题引擎（让出的每一份卷子都像真题）

#### 2.1 升级统一试题数据结构（向后兼容旧 `Paper.items`）
在 `backend/app/services/variants.py`、`grading.py`、`typeset.py` 扩展支持以下字段（旧字段全部保持兼容）：
```python
{
  "question_kind": "single_choice | multi_choice | blank | multi_blank | experiment | essay_multi_part | formula | reaction",
  "stem": "...",
  "sub_questions": [                       # 解答大题 / 实验探究题的多小问结构
    {"label": "(1)", "prompt": "...", "points": 4, "blank_count": 0, "answer": "...", "rubric": [...]},
    {"label": "(2)", "prompt": "...", "points": 6, "blank_count": 0, "answer": "...", "rubric": [...]},
    {"label": "(3)", "prompt": "...", "points": 7, "blank_count": 0, "answer": "...", "rubric": [...]}
  ],
  "choices": ["A选项", "B选项", "C选项", "D选项"],
  "key": "BD",                             # multi_choice 支持多字母排序串，如 "AC" / "ABD"
  "partial_credit": True,                  # 新高考多选题：少选每项得 partial_points，错选得 0 分
  "figure_spec": {"type": "...", "params": {...}, "strict_match": True},
  "competency_tags": ["模型建构", "科学探究"], # 新课标核心素养标签（供双向细目表导出）
  "difficulty_p": 0.58
}
```

#### 2.2 四科真题母题库全面扩充至 252 节点 100% 深度覆盖
- 新增模块化题库包 `backend/app/services/question_bank/`（按学科拆分为 `math_junior.py`、`math_senior.py`、`physics_junior.py`、`physics_senior.py`、`chemistry_junior.py`、`chemistry_senior.py`、`biology_junior.py`、`biology_senior.py`），目标：
  1. **全部 252 个知识点 100% 拥有独立「中档 + 压轴」多步模板**（告别 181 个节点落回单步口算题）；
  2. **真多选题母题**：高中数学（函数性质/立体几何/概率统计/圆锥曲线）与高中物理（力学图像/电磁感应/交流电/光电效应）各至少 25 套 2–3 正确项真多选模板；
  3. **真实实验探究多空题**：覆盖高中物理 12 个必做实验（打点计时器、验证牛二、测电源电动势与内阻、伏安法测电阻等）、初中物理 8 大实验、初高中化学气体制备/滴定/化工流程、生物光合/遗传/对照实验设计，全部采用 `(1)___ (2)___ (3)___` 多空结构；
  4. **多小问梯度压轴大题**：新高考数学 15–19 题（含 19 题新定义 `(1)(2)(3)` 设问）、新高考物理 13–15 题（临界多过程力电大题）、中考数学圆切线与二次函数动点 `(1)(2)(3)` 大题。

#### 2.3 题图强绑定与精准参数化（绝不乱配图）
- 重构 `backend/app/services/diagrams.py`：
  - 建立 **白名单精确匹配原则**：只有题干或模板明确声明 `figure_spec`（或确实属于几何/函数图像/受力/电路/光路/实验装置/系谱/生态曲线类题目）才生成矢量图，**严禁给纯集合/指对数/数列代数题强行挂载无关示意图**；
  - 图内坐标轴刻度、顶点坐标、受力角度（30°/37°/45°/53°）、电阻阻值 `R₁/R₂`、化学装置试剂名、遗传系谱患病涂黑状态**全部由题干参数动态驱动**；
  - 扩充 10+ 新精细矢量图（凸透镜光路实时按物距 $u$ 与焦距 $f$ 算像距 $v$ 画出倒立/正立实虚像、游标卡尺/螺旋测微器精确刻度读数图、多用电表表盘、化学气体制取与尾气吸收装置、有机分子键线式、反射弧结构图、立体几何建系坐标图）。

#### 2.4 单题级动态组卷 API（支撑交互式组卷画布）
在 `backend/app/api/papers.py` 新增：
- `POST /api/v1/papers/{pid}/items/{index}/replace`：按 `mode=same_node | same_module | ai_variant`、`tier=basic|medium|hard` 实时替换试卷中指定单题并重新验算保存；
- `PUT /api/v1/papers/{pid}/items`：支持老师在派发前调序、改单题分值、增删题目（同步更新 `Exam.total_score` 并校验已提交试卷禁止修改）；
- `GET /api/v1/papers/{pid}/spec.xlsx`：导出标准学校教研**双向细目表 Excel**（Sheet1 逐题细目表：题号/大题/题型/模块/知识点/核心素养/难度系数/分值；Sheet2 模块分值占比与难度梯度汇总）。

---

### 战场三：出版级中高考排版与全功能标准答题卡（Typst + Word + OMR）

#### 3.1 A3 双栏骑马钉试卷 + A4 单/双栏切换（`backend/app/services/typeset.py`）
- 新增 `layout: Literal["a4_single", "a4_double", "a3_double"] = "a4_single"` 参数至 `GET /api/v1/papers/{pid}/pdf/{kind}`：
  - **`a3_double`（A3 横向双栏，中国学校最主流考试印制规范）**：
    - A3 横向纸张（420mm × 297mm），左侧竖排密封线（姓名/准考证号/考场/座位号/装订线内不要答题），中间设清晰栏间虚线，正文采用 Typst `columns(2, gutter: 1.4cm)` 自动均衡双栏流式排布，卷头与超宽综合图表自动跨栏居中；
  - **多小问与实验多空排版**：`(1)`、`(2)`、`(3)` 自动悬挂缩进，实验填空采用规范等宽下划线 `________`，选择题按最长选项长度自动切 4 列 / 2×2 / 单列；
  - **Word `.docx` 同步升级**：支持分节双栏排版、左侧页眉竖排密封线表格、无边框 2×2/4 列 OMML 公式选项表，打开 Word 后老师可直接二次排版微调无错乱。

#### 3.2 全功能中高考标准答题卡 PDF（升级 `backend/app/services/omr.py`）
- 除现有快速 OMR 答题卡外，新增 `kind="sheet"`（**标准中高考综合答题卡 PDF**）：
  - 顶部：考试名称、姓名/班级/座位号填写框、**8 位准考证号/SID 条码 + 0–9 涂点阵**、注意事项与缺考标记；
  - 一区：**客观题涂卡区**（每 5 题一组，紧凑横排/竖排 `[A] [B] [C] [D]` 矩形方框，支持单选与多选自动标注）；
  - 二区：**填空与实验作答区**（按题号与空数生成带边框横线区）；
  - 三区：**主观解答题分区作答框**（每道解答大题独立黑色扫描边框 + 题号 + 充足横线/空白作答空间，四角保留定位黑块供扫描切题）。

---

### 战场四：人教版教材知识库升维（名师教研宝典 + 真实向量检索）

#### 4.1 扩展知识库内容深度（`backend/app/models/learning.py` + 离线蒸馏脚本）
在 `KnowledgeCard` 新增（或关联新表 `KnowledgeWorkedExample` & `TextbookExperiment`）：
- `textbook_tree_path`：规范四级路径（如 `高中物理/必修第一册/第三章 相互作用—力/第2节 摩擦力`）；
- `worked_examples`（每点 2–3 道经典例题精讲：`stem`、`thought_process` 破题思路、`solution_primary` 常规解法、`solution_fast` 二级结论秒杀法、`key_takeaway`）；
- `confusion_table`（易混概念对比辨析表，如 `[{"concept_a": "净光合速率", "concept_b": "总光合速率", "difference": "...", "exam_cue": "..."}]`）；
- **教材必做实验专题库**（`GET /api/v1/knowledge/experiments?stage=&subject=`）：独立收录初高中理化生核心必做实验（含实验原理、参数化装置 SVG、操作步骤、数据处理公式、高频误差分析口诀）。

#### 4.2 真实稠密向量检索 + 可交互先修图谱
- 在 `backend/app/services/catalog.py` 新增可选真实 Embedding 索引通道（当配置 `EMBEDDING_MODEL` 如百炼 `text-embedding-v3` 或本地 `sentence-transformers/bge-small-zh-v1.5` 时，离线预计算 252 节点向量缓存至 `backend/data/kb_embeddings.npz`，查询时实时与 BM25F 执行 RRF 融合；未配置时无感回退现有本地 LSA 稠密向量）；
- 重做 `KnowledgeGraphView.tsx`：升级为**可缩放/拖拽的交互式分层 DAG 图谱**（按人教版册别从左到右分层排布节点，点击任意节点高亮其 1–2 跳上游先修与下游后继链路，并直接打开该节点精讲卡或一键出卷）。

---

### 战场五：判断引擎与真实考场级阅卷闭环 + 代码工程治理

#### 5.1 判分引擎升级（`backend/app/services/grading.py`）
- **真多选题部分分判定**：`evaluate_multi_choice(answer, key, max_points)`：完全一致得满分；答案是正确答案的非空真子集得 `round(max_points * len(ans) / len(key), 1)`（或新高考固定 2/3 分）；含任一错项直接 0 分；
- **一题多空复合填空判定**：按空拆解，逐空调用 `numeric / formula / interval / reaction / text` 确定性判定，按命中空数精确汇总得分并逐空输出错因。

#### 5.2 两段式高并发拍卷流水线 + 开箱即用本地 OCR Sidecar
- 升级 `backend/app/services/parser/vision_parser.py`：
  - 新增可开关的 **两段式精细解析**：先用 `services/layout.py` 切出题目区域块（或结合本地 OCR Sidecar），对客观/简短填空优先走本地 OCR + SymPy 双通道核验，对复杂主观大题按题并发调用 VLM 做采分点锚定，降低长卷漏题率并大幅提升 `box` 框选精度；
- 新增 `ocr-sidecar/` 目录（独立轻量化 `FastAPI + RapidOCR/Pix2Text` + `Dockerfile` + `README.md`），实现 `/recognize` 标准接口，直接与 `backend/app/services/ocr_bridge.py` 零配置对接，让私有化部署学校可一键开启本地双通道 OCR。

#### 5.3 后端模块化拆解与质量清理
- 将 `backend/app/api/v3.py`（988 行）按领域拆分为 `api/blueprints.py`、`api/knowledge.py`、`api/grading_stream.py`、`api/panorama.py`、`api/classroom_join.py`；
- 将 `backend/app/core/security.py` 与 `entities.py` 中的 `datetime.utcnow()` 统一升级为 `datetime.now(timezone.utc)`，消除全部 300+ pytest 弃用告警；
- 在 `frontend/` 建立 Playwright 视觉与回归验收脚本，覆盖 `1440×900` 桌面端与 `390×844` 移动端全页面零报错、零溢出、零 `.katex-error` 门禁。

---

## 三、 给 GPT 的 6 阶段分步派工顺序与硬性验收红线

> **执行指令**：请按 **Phase 1 → Phase 6** 顺序逐阶段推进。每完成一个 Phase，必须先跑通该 Phase 的自动化单测 + 构建 + 实际渲染验收，确认零回归后再进入下一阶段。

| 阶段 | 执行重点 | 涉及核心路径 | 强制验收红线（缺一不可） |
| :--- | :--- | :--- | :--- |
| **Phase 1：统一前端设计系统与组件大拆解** | 建立 `components/ui/` 原语库、清理旧 CSS 冲突、接入全站 Toast/骨架屏/空态、拆分 `Practice.tsx` / `Workbench.tsx` / `Workspace.tsx` 并全面换装统一视觉 | `frontend/src/components/ui/*`, `index.css`, `TeacherApp.tsx`, `Workbench.tsx`, `Workspace.tsx`, `ParentApp.tsx`, `StudentApp.tsx` | 全站 0 处遗留 `.panel`/`.flow` 与 Tailwind 混战；`tsc -b && vite build` 0 错误；桌面 `1440×900` 与移动 `390×844` 全页无横向滚动条、无文字重叠、0 控制台错误 |
| **Phase 2：结构化真题引擎与 252 节点母题全覆盖** | 落地真多选/一题多空/多小问解答数据结构、扩充 `question_bank/` 覆盖全部 252 节点三档母题、严格白名单参数化配图（消灭代数题误配图）、实现多选部分分与多空判分 | `backend/app/services/question_bank/*`, `variants.py`, `grading.py`, `diagrams.py`, `tiered_bank.py` | 252/252 节点均有 verified 中档或压轴模板；真多选部分分与多空判分单测 100% 通过；抽检 19 题高考数学与 15 题高考物理卷：0 张无关错配图、所有题图参数与题干一致 |
| **Phase 3：商业级交互式组卷画布 + 出版级 A3/答题卡/细目表导出** | 开发 `ExamStudio` 可编辑仿真试卷（单题换题/调序/改分/AI 改编/实时模块配比）、Typst A3 双栏试卷 PDF、全功能综合答题卡 PDF、Word 双栏密封线、双向细目表 Excel | `frontend/src/features/exam-studio/*`, `backend/app/api/papers.py`, `services/typeset.py`, `services/omr.py` | 实测生成并实际打开检查：① A3 双栏 PDF（密封线、双栏均衡、公式与图清晰）；② 综合答题卡 PDF（准考证号涂点+多选区+主观大题框）；③ Word `.docx` 公式可编辑；④ 细目表 `.xlsx` 汇总公式与分值无误 |
| **Phase 4：人教版知识库升维（例题精讲 + 实验库 + 交互图谱 + 真向量检索）** | 扩充 252 节点经典例题精讲与易混辨析表、上线初高中必做实验专题库、接入可选真实 Embedding 向量检索、升级可交互缩放 DAG 图谱 | `backend/app/models/learning.py`, `services/catalog.py`, `scripts/distill_examples.py`, `frontend/src/components/KnowledgeLibrary.tsx`, `KnowledgeGraphView.tsx` | 知识库左侧支持四级目录浏览，每个知识点可看精讲卡+经典例题+易混辨析+实验专题；点击先修图谱节点可高亮链路并直达出卷；跨科检索 0 串扰 |
| **Phase 5：整班同题横向平铺复核台 + 两段式并发阅卷 + 本地 OCR Sidecar** | 拆分 `ExamUploadAndReview.tsx` 并落地整班同题平铺复核（缩放/旋转/去手写/Canvas 采分点/键盘快审）、两段式切题并发 VLM、新增 `ocr-sidecar/` 独立服务 | `frontend/src/features/grading/*`, `backend/app/services/parser/vision_parser.py`, `ocr-sidecar/*` | 整班同题平铺复核实测支持 `0-9` 改分 + `Enter` 自动切下一异常卡；`ocr-sidecar` 联调 `ocr_bridge.py` 走通填空双通道比对；单份/整班并发批改测试全绿 |
| **Phase 6：后端路由模块化治理 + 全链路回归与发布验收** | 拆分 `v3.py`/`routes.py`、清零 `datetime.utcnow` 告警、同步更新 `miniprogram/` 与 `README.md`、执行全量后端 pytest + 前端构建 + 三端双分辨率 Playwright 截图验收 | `backend/app/api/*`, `backend/tests/*`, `miniprogram/*`, `README.md` | 全量 pytest 100% 通过且告警大幅清零；三端（教师/家长/学生）桌面与移动端实机截图人工核验通过；保护 `.env`/原卷/本地库不入版本库 |

---

## 四、 执行期必须遵守的工程与环境约定（Windows PowerShell 5.1）

1. **隔离测试与数据保护**：
   - 测试必须在临时隔离数据库与临时上传目录运行，**严禁污染 `backend/data/study_diag.db` 或真实原卷**；
   - 严禁打印、提交或改写 `backend/.env` 中的 `VISION_API_KEY` 与生产密钥；
   - OpenCV 在中文路径下必须使用 `np.frombuffer(path.read_bytes(), np.uint8)` + `cv2.imdecode` 与 `cv2.imencode` + `path.write_bytes`，禁止直接调用 `cv2.imread`/`cv2.imwrite`。
2. **标准验证命令（PowerShell 5.1 语法，禁用 `&&`）**：
   ```powershell
   # 后端全量测试
   Set-Location backend; .\.venv\Scripts\python.exe -m pytest -q

   # 前端类型检查与生产构建
   $env:PATH = "$env:ProgramFiles\nodejs;$env:PATH"; Set-Location frontend; npm.cmd run build
   ```
3. **每次交付必附证据**：
   - 自动化测试通过数量与耗时；
   - 前端构建 0 错误输出；
   - 实际打开/检查导出文档（A3/A4 PDF、Word、答题卡、细目表 Excel）的结果确认；
   - 桌面 `1440×900` 与移动 `390×844` 实机浏览器渲染状态（控制台错误 `0`、失败请求 `0`、`.katex-error` 为 `0`）。
