import { Loader2, Zap } from 'lucide-react'
import { Button, FileDrop, Input, Pressable, Select } from '../../components/ui'
import { SUBJECT_META, type SubjectType } from '../../types'

import { SUBJECTS } from './subjects'
import type { useGrading } from './useGrading'
export function ClassUpload(model: ReturnType<typeof useGrading>) {
  const {
    subject,
    setSubject,
    title,
    setTitle,
    examDate,
    setExamDate,
    totalScore,
    setTotalScore,
    batchSelectedIds,
    setBatchSelectedIds,
    batchFiles,
    setBatchFiles,
    batchDemo,
    batchBusy,
    batchEvents,
    openDetail,
    batchEligible,
    batchFirstStage,
    toggleBatchStudent,
    handleBatchUpload,
  } = model

  return (
    <>
      <form onSubmit={handleBatchUpload} className="space-y-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">整班自由卷 · 按学生顺序上传</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            首份卷子自动建立全班共享的题干与课标知识点母版缓存，其余学生 4
            路并发解析并统一对齐知识点口径，大幅提速并降低视觉调用成本。
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">科目</label>
            <Select
              value={subject}
              onChange={(e) => {
                setSubject(e.target.value as SubjectType)
                setBatchSelectedIds([])
              }}
              className="w-full text-sm"
            >
              {SUBJECTS.map((s) => (
                <option key={s} value={s}>
                  {SUBJECT_META[s].label}
                </option>
              ))}
            </Select>
          </div>
          <div className="md:col-span-2">
            <label className="block text-xs font-medium text-slate-600 mb-1">
              整班统一试卷名称（母版缓存键）
            </label>
            <Input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="例如：高二(3)班物理期中联考卷"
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

        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-600">
              勾选同阶段参试学生（已选 {batchSelectedIds.length} 人）
            </span>
            <div className="flex items-center gap-2 text-xs">
              <Pressable
                type="button"
                className="text-teal-700 hover:underline"
                onClick={() => {
                  const stageToUse = batchFirstStage || batchEligible[0]?.stage
                  setBatchSelectedIds(batchEligible.filter((s) => s.stage === stageToUse).map((s) => s.id))
                }}
              >
                全选同学段
              </Pressable>
              <Pressable
                type="button"
                className="text-slate-500 hover:underline"
                onClick={() => setBatchSelectedIds([])}
              >
                清空
              </Pressable>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            {batchEligible.map((s) => {
              const checked = batchSelectedIds.includes(s.id)
              const stageMismatch = Boolean(batchFirstStage && s.stage !== batchFirstStage && !checked)
              return (
                <Pressable
                  key={s.id}
                  type="button"
                  disabled={stageMismatch}
                  onClick={() => toggleBatchStudent(s.id)}
                  className={`px-3 py-1.5 rounded-lg text-xs border transition-colors ${
                    checked
                      ? 'bg-teal-600 text-white border-teal-600 font-medium'
                      : stageMismatch
                        ? 'bg-slate-50 text-slate-300 border-slate-100 cursor-not-allowed'
                        : 'bg-white text-slate-700 border-slate-200 hover:border-slate-400'
                  }`}
                >
                  {s.name} · {s.grade_label}
                </Pressable>
              )
            })}
          </div>
        </div>

        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
          {!batchDemo && (
            <FileDrop
              label={'按勾选顺序上传 ' + batchSelectedIds.length + ' 份试卷'}
              files={batchFiles}
              choose={setBatchFiles}
              disabled={batchBusy}
            />
          )}
          <Button
            variant="primary"
            size="lg"
            type="submit"
            disabled={batchBusy || batchSelectedIds.length === 0}
            className="shrink-0"
          >
            {batchBusy ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                并发流式批改中 ({batchEvents.length}/{batchSelectedIds.length})...
              </>
            ) : (
              <>
                <Zap className="w-4 h-4" />
                启动整班并发批改
              </>
            )}
          </Button>
        </div>

        {batchEvents.length > 0 && (
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2.5 pt-2">
            {batchEvents.map((ev, idx) => (
              <div
                key={idx}
                className={`rounded-lg border p-3 text-xs space-y-1.5 ${
                  ev.error ? 'border-red-200 bg-red-50/50' : 'border-slate-200 bg-slate-50/60'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-900">
                    {ev.student_name || `学生 #${ev.student_id}`}
                  </span>
                  {ev.error ? (
                    <span className="text-red-700 font-medium">失败</span>
                  ) : (
                    <span className="font-semibold tabular-nums text-slate-800">{ev.score} 分</span>
                  )}
                </div>
                {ev.error ? (
                  <p className="text-red-700">{ev.error}</p>
                ) : (
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`px-1.5 py-0.5 rounded text-[11px] font-medium ${
                        ev.cache_reused ? 'bg-emerald-50 text-emerald-700' : 'bg-sky-50 text-sky-700'
                      }`}
                    >
                      {ev.cache_reused ? '已复用同卷母版缓存' : '首份建立同卷母版'}
                    </span>
                    {ev.submission_id && (
                      <Pressable
                        type="button"
                        onClick={() => openDetail(ev.submission_id!)}
                        className="text-teal-700 font-medium hover:underline"
                      >
                        打开校对 →
                      </Pressable>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </form>
      {(batchBusy || batchEvents.length > 0) && (
<div role="progressbar" aria-label="整班识别进度" aria-valuemin={0} aria-valuemax={batchSelectedIds.length||1} aria-valuenow={Math.min(batchEvents.length,batchSelectedIds.length||1)} className="ui-meter">
<span className="ui-fill" style={{width: Math.min(100,batchEvents.length*100/(batchSelectedIds.length||1))+'%',background:'var(--accent)'}}/>
</div>
      )}
    </>
  )
}
