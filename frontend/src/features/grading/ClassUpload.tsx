import { AlertTriangle, Bot, CheckCircle2, Loader2, Zap } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Button, FileDrop, Input, Pressable, Select } from '../../components/ui'
import { api } from '../../lib/api'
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
    retryTaskCtx,
    cancelRetryMode,
  } = model
  const [agentInfo, setAgentInfo] = useState<{ active: boolean; name: string } | null>(null)
  useEffect(() => {
    const refresh = () => {
      api
        .getAgentBridgeConfig()
        .then((c) =>
          setAgentInfo({
            active: Boolean(c.global_routing_active),
            name: c.vision_agent_name || c.preferred_agent_name,
          }),
        )
        .catch(() => {})
    }
    refresh()
    window.addEventListener('lixi:agent-config-changed', refresh)
    return () => window.removeEventListener('lixi:agent-config-changed', refresh)
  }, [])
  const shortVisionAgent = agentInfo ? agentInfo.name.replace(/\s*[（(][^）)]*[）)]/g, '').trim() : ''

  const precheck = useMemo(() => {
    const names = new Map<string, number>()
    for (const f of batchFiles) {
      names.set(f.name, (names.get(f.name) || 0) + 1)
    }
    const studentById = new Map(batchEligible.map((s) => [s.id, s]))
    const rows = batchSelectedIds.map((sid, idx) => {
      const f = batchFiles[idx]
      const st = studentById.get(sid)
      const issues: string[] = []
      if (!batchDemo) {
        if (!f) issues.push('待分配文件')
        else {
          if (f.size > 25 * 1024 * 1024) issues.push('超过 25 MB 限制')
          if ((names.get(f.name) || 0) > 1) issues.push('文件名重复')
        }
      }
      return {
        idx,
        studentName: st ? `${st.name} · ${st.grade_label}` : `学生 #${sid}`,
        fileName: f ? `${f.name} (${(f.size / 1024 / 1024).toFixed(2)} MB)` : batchDemo ? '无图演示样本' : '未匹配文件',
        issues,
      }
    })
    const extraFiles = !batchDemo && batchFiles.length > batchSelectedIds.length ? batchFiles.length - batchSelectedIds.length : 0
    return { rows, extraFiles }
  }, [batchSelectedIds, batchFiles, batchEligible, batchDemo])

  return (
    <>
      <form onSubmit={handleBatchUpload} className="space-y-4">
        {retryTaskCtx && (
          <div
            role="status"
            className="rounded-2xl border border-sky-200 bg-sky-50/80 p-3.5 text-xs text-slate-800 space-y-1.5"
          >
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className="font-semibold text-sky-950">
                失败项精准重试 · {retryTaskCtx.taskTitle}（仅重提 {retryTaskCtx.failedStudentIds.length} 名失败学生）
              </span>
              <Button variant="ghost" size="sm" type="button" onClick={cancelRetryMode} disabled={batchBusy}>
                退出重试模式
              </Button>
            </div>
            <p className="text-slate-600">
              {retryTaskCtx.needsReattach
                ? `原文件不在当前会话内存中，请仅为下方已锁定的失败学生重新选择对应原卷（${retryTaskCtx.missingLabels.join('、')}），再点击「仅提交失败项重试」。已成功和结果待核对项不会重复提交。`
                : '已自动复用本会话缓存的失败项文件并重新提交，已成功和结果待核对项不会重复提交。'}
            </p>
          </div>
        )}
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-slate-900">整班自由卷 · 按学生顺序上传</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              {agentInfo?.active
                ? `已按全局设置路由至「${agentInfo.name}」识图批改（免 API Key），逐生派发并在 Agent 回写后统一进入待复核队列。`
                : '首份卷子自动建立全班共享的题干与课标知识点母版缓存，其余学生 4 路并发解析并统一对齐知识点口径，大幅提速并降低视觉调用成本。'}
            </p>
          </div>
          {agentInfo?.active && (
            <span className="inline-flex items-center gap-1 rounded-full bg-teal-50 text-teal-800 border border-teal-200 px-2.5 py-1 text-[11px] font-semibold">
              <Bot className="w-3.5 h-3.5" />
              识图 Agent：{shortVisionAgent}
            </span>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">科目</label>
            <Select
              disabled={Boolean(retryTaskCtx) || batchBusy}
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
            {!retryTaskCtx && <div className="flex items-center gap-2 text-xs">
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
            </div>}
          </div>
          <div className="flex flex-wrap gap-2">
            {batchEligible.map((s) => {
              const checked = batchSelectedIds.includes(s.id)
              const lockedOut = Boolean(retryTaskCtx) || batchBusy
              const stageMismatch = Boolean(batchFirstStage && s.stage !== batchFirstStage && !checked)
              return (
                <Pressable
                  key={s.id}
                  type="button"
                  disabled={stageMismatch || lockedOut}
                  onClick={() => toggleBatchStudent(s.id)}
                  className={`px-3 py-1.5 rounded-lg text-xs border transition-colors ${
                    checked
                      ? 'bg-teal-600 text-white border-teal-600 font-medium'
                      : stageMismatch || lockedOut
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
                {retryTaskCtx
                  ? '仅提交失败项重试'
                  : agentInfo?.active
                    ? `交由 ${shortVisionAgent} 整班批改`
                    : '启动整班并发批改'}
              </>
            )}
          </Button>
        </div>

        {batchSelectedIds.length > 0 && (batchFiles.length > 0 || batchDemo) && (
          <div className="rounded-2xl border border-slate-200/80 bg-slate-50/70 p-3 space-y-2 text-xs">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className="font-semibold text-slate-800">
                导入预检 · 文件 → 学生对应表（共 {batchSelectedIds.length} 人 / {batchDemo ? '演示模式' : `${batchFiles.length} 个文件`}）
              </span>
              {precheck.extraFiles > 0 && (
                <span className="text-rose-700 font-medium inline-flex items-center gap-1">
                  <AlertTriangle className="w-3.5 h-3.5" />
                  多出 {precheck.extraFiles} 个未分配文件，请核对后再提交
                </span>
              )}
            </div>
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-1.5 max-h-40 overflow-y-auto">
              {precheck.rows.map((r) => (
                <div
                  key={r.idx}
                  className={`flex items-center justify-between gap-2 rounded-xl px-2.5 py-1.5 border ${
                    r.issues.length > 0 ? 'border-rose-200 bg-rose-50/70 text-rose-800' : 'border-slate-200/80 bg-white text-slate-700'
                  }`}
                >
                  <span className="truncate font-medium">
                    #{r.idx + 1} {r.studentName}
                  </span>
                  <span className="truncate max-w-[140px] text-[11px] inline-flex items-center gap-1 shrink-0" title={r.fileName}>
                    {r.issues.length > 0 ? (
                      <AlertTriangle className="w-3 h-3 text-rose-600 shrink-0" />
                    ) : (
                      <CheckCircle2 className="w-3 h-3 text-emerald-600 shrink-0" />
                    )}
                    {r.issues[0] || r.fileName}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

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
