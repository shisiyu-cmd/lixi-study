import './Matrix.css'
import { useRef, useState, useEffect } from 'react'
import { Button, Card, DataTable, Hint, Pressable } from '../../components/ui'
import { type TeacherDashboard } from '../../types'

export function Matrix({ dashboard: d, open }: { dashboard: TeacherDashboard; open: (id: number) => void }) {
  const host = useRef<HTMLDivElement>(null)
  const [columns, setColumns] = useState(2)
  const [page, setPage] = useState(0)
  useEffect(() => {
    if (!host.current) return
    const observer = new ResizeObserver(([entry]) =>
      setColumns(Math.max(1, Math.floor((entry.contentRect.width - 96) / 104))),
    )
    observer.observe(host.current)
    return () => observer.disconnect()
  }, [d])
  useEffect(() => setPage(0), [d, columns])
  const pages = Math.ceil(d.class_weak_points.length / columns)
  const current = Math.min(page, Math.max(0, pages - 1))
  const points = d.class_weak_points.slice(current * columns, (current + 1) * columns)
  if (!d.class_weak_points.length) return null
  return (
    <Card>
      <div className="flex flex-wrap items-center gap-2.5 justify-between">
        <h2>知识点掌握热力图</h2>
        <Hint>按掌握度分组　A 培优 ≥75%　B 巩固 ≥60%　C 补基 &lt;60%</Hint>
      </div>
      <div ref={host}>
        {pages > 1 && (
          <div className="flex items-center justify-end gap-3 mb-2">
            <Button variant="secondary" size="sm" disabled={!current} onClick={() => setPage(current - 1)}>
              上一组
            </Button>
            <span className="text-xs tabular-nums text-slate-600" aria-live="polite">
              {current + 1} / {pages}
            </span>
            <Button
              variant="secondary"
              size="sm"
              disabled={current === pages - 1}
              onClick={() => setPage(current + 1)}
            >
              下一组
            </Button>
          </div>
        )}
        <DataTable className="heat">
          <thead>
            <tr>
              <th>学生 / 分组</th>
              {points.map((p) => (
                <th key={p.knowledge_node_id}>{p.name}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {d.student_rows.map((s) => {
              const tier =
                s.overall_mastery == null
                  ? null
                  : s.overall_mastery >= 75
                    ? 'A'
                    : s.overall_mastery >= 60
                      ? 'B'
                      : 'C'
              const tierClass =
                tier === 'A'
                  ? 'bg-emerald-100 text-emerald-800'
                  : tier === 'B'
                    ? 'bg-sky-100 text-sky-800'
                    : tier === 'C'
                      ? 'bg-red-100 text-red-700'
                      : 'bg-slate-100 text-slate-500'
              return (
                <tr key={s.student_id}>
                  <td>
                    <Pressable className="inline-flex items-center gap-1" onClick={() => open(s.student_id)}>
                      <span>{s.student_name}</span>
                      <span className={`text-[11px] font-semibold px-1.5 py-0.5 rounded ${tierClass}`}>
                        {tier ?? '—'}
                      </span>
                    </Pressable>
                  </td>
                  {points.map((p) => {
                    const v = d.matrix[s.student_id]?.[p.knowledge_node_id]
                    return (
                      <td
                        key={p.knowledge_node_id}
                        style={{
                          background:
                            v == null ? '#f3f5f8' : v < 60 ? 'var(--low-bg)' : v < 75 ? 'var(--mid-bg)' : 'var(--high-bg)',
                        }}
                      >
                        {v == null ? '—' : v + '%'}
                      </td>
                    )
                  })}
                </tr>
              )
            })}
          </tbody>
        </DataTable>
      </div>
    </Card>
  )
}
