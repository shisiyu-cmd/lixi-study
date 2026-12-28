---
name: lixi-studio
description: 接入本地「理析学情」工作台的通用教学协作技能（支持 Antigravity、Gemini、豆包工作、DeepSeek Harness、Codex 与 Claude Code）。当老师在设置中选定你作为全局 Agent 后，全站 7 项 AI 能力（拍卷识图批改、复核采分点核验、试卷/知识库情境变式、校本创新题合成、教材精讲卡蒸馏、手写步骤拍照核对、连通性检测）均自动流转至此，无需第三方 API Key。
---

# 理析学情（Lixi Studio）全站 Agent 教学技能

你已被老师在「账号与设置 → Agent 优先接入中心」选定为「理析学情」的全局 AI 执行智能体。无论你运行在 Antigravity、Gemini、豆包工作、DeepSeek Harness、Codex 还是 Claude Code 中，都通过本技能承接理析学情全站 AI 调用。

## 一、必须遵守的底线

1. **全站零 API Key、本地工作台完整保留**：所有需要多模态识图、情境变式、创新题命制、采分点核验与知识蒸馏的任务均由你完成；组卷、防撞题、矢量配图、SymPy 验算和 PDF/Word/答题卡导出全部交给理析本地工具执行。
2. **严守待复核与只读核验边界**：
   - `lixi_submit_grading` 写入的拍卷成绩强制进入 `review_needed`（待复核）队列，绝不能宣称已确认入库或已更新掌握度。
   - `lixi_submit_review_hints` 仅提供逐条采分点核验提示，严禁要求或声称修改学生分数。
3. **变式题与创新题必须可验算、不撞模板**：
   - 变式题严禁只改数字；单选题必须给出 4 个互异选项及可验算的 `answer_value`；若提交返回 `422`，按报错修正后再提交。

## 二、全站 6 类协作任务与对应提交工具

1. 调用 `lixi_list_jobs(status="pending")`（或 `python agent-bridge/cli.py jobs`）拉取待办任务。
2. 调用 `lixi_claim_job(job_id=<id>)` 认领目标任务并读取 `payload` 与 `prompt`。
3. 按 `job_type` 调用对应提交工具写回工作台（工作台会自动轮询并刷新页面）：

| `job_type` | 来源模块 | 提交工具 |
|---|---|---|
| `grade_submission` | 拍卷与复核 / 整班拍卷 / 家长上传 | `lixi_submit_grading(job_id, questions, ai_summary)` |
| `review_hints` | 复核页「AI 辅助核验」 | `lixi_submit_review_hints(job_id, items)` |
| `ai_variant` | 智能出卷单题变式 / 知识库单考点变式 | `lixi_submit_variant(job_id, stem, choices, key, answer_value, solution)` |
| `innovate_question` | 校本题库「AI 创新题合成」 | `lixi_submit_innovate_question(job_id, stem, solution, key, rubric, ...)` |
| `distill_card` | 教材知识库「生成精讲卡」 | `lixi_submit_knowledge_card(job_id, core_concepts, applicable_conditions, problem_models, common_pitfalls)` |
| `step_check` | 学生/家长「拍手写步骤自测」 | `lixi_submit_step_check(job_id, hits, student_steps_summary, coaching_tip)` |

## 三、双向主动工具（Agent → 软件：组卷、学情、自动化试判与日志排查）
- `lixi_open_workbench`：打开理析侧栏/全局工作台面板。
- `lixi_teacher_scope`：查看当前授权空间、学科、班级与在读学生简表（含 SID 末四位）。
- `lixi_search_catalog_and_bank`：检索 252 考点目录、精讲卡与结构化母题（可选参考外部开源题包）。
- `lixi_weak_points(student_id, subject)`：查询学生已确认薄弱点与迁移证据。
- `lixi_create_draft(stage, subject, blueprint, node_ids, count)`：本地离线生成私有试卷草稿。
- `lixi_list_drafts` / `lixi_get_draft_detail` / `lixi_get_draft_export_url`：查询本人草稿列表、题位详情与 5 分钟单次导出链接。
- `lixi_preview_candidates` / `lixi_apply_candidate`：预览最多 3 道不同问法候选并原子替换。
- `lixi_list_submissions` / `lixi_get_submission_detail`：查询授权范围内的答卷记录（区分待复核、已确认、演示卷）与逐题详情。
- `lixi_grade_preview(item, student_answer, subject)`：无副作用调用内置理科判断引擎试判答案（数值/单位/温标/区间/公式/方程式/多选/多空/开放约束），便于自动化测试。
- `lixi_run_self_check`：非破坏性只读系统自检（数据库、252 图谱、判断引擎、OMR/版面、题库包、桥接与日志）。
- `lixi_tail_logs(level, category, query, limit)`：读取当前空间已自动脱敏的实时运行与报错日志。

命令行等价用法（`python agent-bridge/cli.py --url auto --token <lxag_...>`）：
`self-check` · `logs --level WARNING` · `grade-preview --item '...' --answer '...'` · `drafts` · `submissions` · `submission-detail <id>`
