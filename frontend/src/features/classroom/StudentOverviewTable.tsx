import { Button, Card, DataTable, Meter, Pressable } from '../../components/ui'
import type { TeacherDashboard } from '../../types'

export function StudentOverviewTable({ dashboard, subjectLabel, setSelectedStudentId, setPanoramaStudentId }: {
  dashboard: TeacherDashboard | null
  subjectLabel: string
  setSelectedStudentId: (id: number) => void
  setPanoramaStudentId: (id: number) => void
}) {
  return (
    <Card className="block overflow-hidden p-0">
      <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-slate-900">学生{subjectLabel}学情汇总</h3>
      </div>
      <div className="overflow-x-auto">
        <DataTable responsive className="w-full min-w-[680px] text-sm text-left">
          <thead className="bg-slate-50 text-xs text-slate-500">
            <tr>
              <th className="px-4 py-2.5 font-medium whitespace-nowrap">学生</th>
              <th className="px-4 py-2.5 font-medium whitespace-nowrap">班级 / 辅导组</th>
              <th className="px-4 py-2.5 font-medium whitespace-nowrap">卷数</th>
              <th className="px-4 py-2.5 font-medium whitespace-nowrap">最近得分率</th>
              <th className="px-4 py-2.5 font-medium whitespace-nowrap">综合掌握度</th>
              <th className="px-4 py-2.5 font-medium whitespace-nowrap">最突出薄弱项</th>
              <th className="px-4 py-2.5 font-medium text-right whitespace-nowrap">操作</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {(dashboard?.student_rows || []).map((row) => (
              <tr
                key={row.student_id}
                onClick={() => setSelectedStudentId(row.student_id)}
                className="hover:bg-slate-50/80 cursor-pointer"
              >
                <td data-label="学生" className="px-4 py-3 whitespace-nowrap">
                  <div className="font-medium text-slate-900 flex flex-wrap items-center gap-1.5">
                    <span className="whitespace-nowrap">{row.student_name}</span>
                    {row.pending_review_count > 0 && (
                      <span className="whitespace-nowrap shrink-0 text-[10px] px-2 py-0.5 rounded-full bg-sky-100 text-sky-800 font-semibold">
                        {row.pending_review_count} 份待校对
                      </span>
                    )}
                  </div>
                  <div className="text-xs text-slate-400 whitespace-nowrap">{row.grade_label}</div>
                </td>
                <td data-label="班级 / 辅导组" className="px-4 py-3 text-xs text-slate-600">
                  {row.classroom_name || '—'}
                </td>
                <td data-label="卷数" className="px-4 py-3 tabular-nums text-slate-700">
                  {row.submission_count}
                </td>
                <td
                  data-label="最近得分率"
                  className="px-4 py-3 tabular-nums font-medium text-slate-800"
                >
                  {row.latest_score_rate !== null && row.latest_score_rate !== undefined
                    ? `${row.latest_score_rate.toFixed(1)}%`
                    : '—'}
                </td>
                <td data-label="综合掌握度" className="px-4 py-3 tabular-nums font-bold">
                  {row.overall_mastery !== null && row.overall_mastery !== undefined ? (
                    <div className="grid gap-1.5 min-w-16">
                      <span
                        className={
                          row.overall_mastery < 60
                            ? 'text-red-600'
                            : row.overall_mastery < 75
                              ? 'text-sky-600'
                              : 'text-emerald-700'
                        }
                      >
                        {row.overall_mastery.toFixed(1)}%
                      </span>
                      <Meter label={row.student_name + '综合掌握度'} value={row.overall_mastery} />
                    </div>
                  ) : (
                    <span className="text-slate-400 font-normal">暂无</span>
                  )}
                </td>
                <td
                  data-label="最突出薄弱项"
                  className="px-4 py-3 text-xs text-red-700 font-medium"
                >
                  {row.top_weak_point || <span className="text-slate-400 font-normal">—</span>}
                </td>
                <td data-label="操作" className="px-4 py-3 text-right">
                  <div className="inline-flex flex-wrap items-center gap-2">
                    <Button
                      type="button"
                      variant="glass"
                      size="sm"
                      onClick={(e) => {
                        e.stopPropagation()
                        setPanoramaStudentId(row.student_id)
                      }}
                      className="whitespace-nowrap !min-h-7 !px-3"
                    >
                      四科全景
                    </Button>
                    <Pressable
                      type="button"
                      className="whitespace-nowrap text-xs font-semibold text-blue-700"
                      onClick={(event) => {
                        event.stopPropagation()
                        setSelectedStudentId(row.student_id)
                      }}
                    >
                      深度诊断 →
                    </Pressable>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
      </div>
    </Card>
  )
}
