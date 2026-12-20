import { Loader2, Sparkles } from 'lucide-react'
import { Button, FileDrop, Input, Select } from '../../components/ui'
import { STAGE_LABELS, SUBJECT_META, type SubjectType } from '../../types'

import { SUBJECTS } from './subjects'
import type { useGrading } from './useGrading'
export function SingleUpload(model: ReturnType<typeof useGrading>) {
  const {
    students,
    studentId,
    setStudentId,
    subject,
    setSubject,
    title,
    setTitle,
    examDate,
    setExamDate,
    totalScore,
    setTotalScore,
    files,
    setFiles,
    demoMode,
    uploading,
    handleUpload,
  } = model

  return (
    <>
      <form onSubmit={handleUpload} className="space-y-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">自由拍卷上传与 AI 智能解析</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            图片或 PDF
            将发送给已配置的视觉服务，请先遮盖个人信息。识别后由老师确认成绩，并自动生成去手写空白卷。
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">学生</label>
            <Select
              value={studentId}
              onChange={(e) => setStudentId(Number(e.target.value))}
              className="w-full text-sm"
            >
              {students.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} ({STAGE_LABELS[s.stage]} · {s.grade_label})
                </option>
              ))}
            </Select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">科目</label>
            <Select
              value={subject}
              onChange={(e) => setSubject(e.target.value as SubjectType)}
              className="w-full text-sm"
            >
              {(students.find((st) => st.id === studentId)?.subjects || SUBJECTS).map((s) => (
                <option key={s} value={s}>
                  {SUBJECT_META[s].label}
                </option>
              ))}
            </Select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">试卷/测验名称</label>
            <Input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="例如：高二物理电磁场周测"
              className="w-full text-sm"
            />
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">考试日期</label>
              <Input
                type="date"
                value={examDate}
                onChange={(e) => setExamDate(e.target.value)}
                className="w-full text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">卷面满分</label>
              <Input
                type="number"
                value={totalScore}
                onChange={(e) => setTotalScore(e.target.value)}
                className="w-full text-sm"
              />
            </div>
          </div>
        </div>

        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
          {!demoMode && (
            <FileDrop label="试卷照片或 PDF" files={files} choose={setFiles} disabled={uploading} />
          )}
          <Button variant="primary" size="lg" type="submit" disabled={uploading} className="shrink-0">
            {uploading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                正在识别解析...
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4" />
                开始智能解析
              </>
            )}
          </Button>
        </div>
      </form>
    </>
  )
}
