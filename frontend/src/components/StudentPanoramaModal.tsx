import { Meter } from './ui'
import { ArrowRight, Layers, Sparkles, TrendingUp } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { STAGE_LABELS, SUBJECT_META, type StudentPanorama, type SubjectType } from '../types'
import { Button, Modal, Pressable, Skeleton } from './ui'

interface Props {
  studentId: number | null
  onClose: () => void
  onSelectSubject: (studentId: number, subject: SubjectType) => void
}

export function StudentPanoramaModal({ studentId, onClose, onSelectSubject }: Props) {
  const [data, setData] = useState<StudentPanorama | null>(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState('')

  useEffect(() => {
    if (!studentId) return
    let live = true
    setLoading(true)
    setErr('')
    setData(null)
    api
      .getStudentPanorama(studentId)
      .then((res) => {
        if (live) setData(res)
      })
      .catch((e) => {
        if (live) setErr(e instanceof Error ? e.message : '加载跨科全景失败')
      })
      .finally(() => {
        if (live) setLoading(false)
      })
    return () => {
      live = false
    }
  }, [studentId])

  if (!studentId) return null

  return (
    <Modal
      open={!!studentId}
      onClose={onClose}
      title={data ? `${data.student_name} · 多科全景学情视图` : '多科全景学情视图'}
      subtitle={
        data
          ? `${STAGE_LABELS[data.stage]} · ${data.grade_label} · 已授权 ${data.authorized_subjects.length} 科 · 跨科综合掌握度 ${data.overall_avg_mastery}%`
          : '汇总该生在已授权理科中的横向掌握对比与优先提分科'
      }
      width="max-w-4xl"
    >
      {loading && <Skeleton rows={5} />}
      {err && <div className="p-3 rounded-lg bg-red-50 text-red-700 text-xs">{err}</div>}
      {data && (
        <div className="space-y-4">
          {data.priority_subject && (
            <div className="rounded-xl border border-teal-200 bg-teal-50/70 px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs text-teal-900">
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-teal-700 shrink-0" />
                <span>
                  多科辅导优先级建议：当前优先聚焦{' '}
                  <strong className="font-semibold">{SUBJECT_META[data.priority_subject].label}</strong>
                  （可一键切入该科详细诊断与靶向出卷）
                </span>
              </div>
              <Button
                variant="primary"
                type="button"
                onClick={() => {
                  onSelectSubject(data.student_id, data.priority_subject!)
                  onClose()
                }}
              >
                进入优先学科
                <ArrowRight className="w-3.5 h-3.5" />
              </Button>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
            {data.subjects.map((item) => {
              const sm = SUBJECT_META[item.subject]
              const isPriority = item.subject === data.priority_subject
              return (
                <div
                  key={item.subject}
                  className={`rounded-xl border p-4 space-y-3 bg-white ${
                    isPriority ? 'border-teal-400 ring-1 ring-teal-200' : 'border-slate-200'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className={`px-2 py-0.5 rounded text-xs font-semibold ${sm.bgSoft} ${sm.text}`}>
                        {item.label}
                      </span>
                      {isPriority && (
                        <span className="text-[11px] px-1.5 py-0.5 rounded bg-indigo-100 text-indigo-800 font-medium">
                          优先提分科
                        </span>
                      )}
                    </div>
                    <span className="text-xs text-slate-400">{item.submission_count} 份试卷</span>
                  </div>

                  <div className="grid grid-cols-3 gap-2 text-center">
                    <div className="rounded-lg bg-slate-50 py-2 px-1">
                      <div className="text-[11px] text-slate-500">综合掌握</div>
                      {item.submission_count > 0 && (
                        <div className="my-2 mx-1">
                          <Meter label={item.label} value={item.overall_mastery} />
                        </div>
                      )}
                      <div
                        className={`text-base font-bold tabular-nums ${
                          item.submission_count === 0
                            ? 'text-slate-400'
                            : item.overall_mastery < 60
                              ? 'text-red-600'
                              : item.overall_mastery < 75
                                ? 'text-sky-700'
                                : 'text-emerald-700'
                        }`}
                      >
                        {item.submission_count ? `${item.overall_mastery}%` : '—'}
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-50 py-2 px-1">
                      <div className="text-[11px] text-slate-500">IRT 能力</div>
                      <div className="text-base font-bold tabular-nums text-slate-800">
                        {item.submission_count ? item.ability_score : '—'}
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-50 py-2 px-1">
                      <div className="text-[11px] text-slate-500">可提分空间</div>
                      <div className="text-base font-bold tabular-nums text-teal-700">
                        {item.potential_gain > 0 ? `+${item.potential_gain}` : '—'}
                      </div>
                    </div>
                  </div>

                  {item.top_weak_points.length > 0 ? (
                    <div className="space-y-1.5">
                      <div className="text-[11px] font-medium text-slate-500 flex items-center gap-1">
                        <Layers className="w-3 h-3" /> 核心失分知识点
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {item.top_weak_points.map((wp) => (
                          <span
                            key={wp.id}
                            className={`text-[11px] px-2 py-0.5 rounded border font-medium ${
                              wp.mastery_score < 60
                                ? 'bg-red-50 border-red-200 text-red-700'
                                : 'bg-indigo-50 border-indigo-200 text-indigo-800'
                            }`}
                          >
                            {wp.name} · {Math.round(wp.mastery_score)}%
                          </span>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <div className="text-xs text-slate-400 py-1">
                      {item.submission_count > 0 ? '各知识点均在良好线以上' : '暂无测验记录'}
                    </div>
                  )}

                  {Object.keys(item.abilities || {}).length > 0 && (
                    <div className="pt-1 border-t border-slate-100 grid grid-cols-2 gap-x-3 gap-y-1">
                      {Object.entries(item.abilities).map(([dim, val]) => (
                        <div key={dim} className="flex items-center justify-between text-[11px]">
                          <span className="text-slate-500">{dim}</span>
                          <span className="font-semibold tabular-nums text-slate-700">{val}%</span>
                        </div>
                      ))}
                    </div>
                  )}

                  <div className="pt-1 flex justify-end">
                    <Pressable
                      type="button"
                      onClick={() => {
                        onSelectSubject(data.student_id, item.subject)
                        onClose()
                      }}
                      className="inline-flex items-center gap-1 text-xs font-medium text-teal-700 hover:text-teal-900"
                    >
                      <TrendingUp className="w-3.5 h-3.5" />
                      进入{item.label}深度诊断 →
                    </Pressable>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}
    </Modal>
  )
}
