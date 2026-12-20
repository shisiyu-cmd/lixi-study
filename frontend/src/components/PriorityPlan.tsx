import { Target } from 'lucide-react'
import type { StageType, StudentDiagnosisReport, SubjectType } from '../types'
import { Button, Card, Meter } from './ui'

export function PriorityPlan({ report, onPracticeNode, practiceLabel }: {
  report: StudentDiagnosisReport
  onPracticeNode?: (nodeId: number, subject: SubjectType, stage: StageType) => void
  practiceLabel?: string
}) {
  if (!report.roi_roadmap?.length) return null
  return (
    <Card className="block p-4 sm:p-5 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Target className="w-4 h-4 text-teal-700" />
          <h3 className="text-sm font-bold text-slate-900">优先提分计划</h3>
          <span className="text-[11px] px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 font-medium">
            按预计每小时提分排序
          </span>
        </div>
        {report.cognitive_summary?.innovation_gap_alert && (
          <span className="text-xs px-3 py-2 rounded-lg bg-indigo-50 text-indigo-900 font-semibold">
            情境创新题失分预警 · 建议优先练新情境建模
          </span>
        )}
      </div>

      <div className="roi-grid">
        {report.roi_roadmap.slice(0, 6).map((item, index) => (
          <article
            key={item.knowledge_node_id}
            className="grid content-between gap-3 p-3.5 bg-slate-50 rounded-xl"
          >
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="rounded-md bg-indigo-100 px-2 py-1 text-indigo-900">
                优先 {index + 1} · {item.effort_level}
              </span>
              <span className="text-teal-800 font-semibold">
                预计 +{item.expected_point_gain.toFixed(1)} 分
              </span>
            </div>
            <div>
              <div className="text-xs text-slate-600">{item.module}</div>
              <h4 className="text-sm font-semibold mt-1">{item.name}</h4>
            </div>
            <div className="text-xs text-slate-600 grid gap-2">
              <div className="flex flex-wrap justify-between gap-1">
                <span>
                  掌握 {item.current_mastery}% → 目标 {item.target_mastery}%
                </span>
                <span>约 {item.effort_hours} 小时</span>
              </div>
              <Meter value={item.current_mastery} target={item.target_mastery} label={item.name} />
            </div>
            {onPracticeNode && (
              <Button
                size="sm"
                variant="glass"
                className="w-full justify-center"
                onClick={() => onPracticeNode(item.knowledge_node_id, report.subject, report.stage)}
              >
                {practiceLabel || '专项提分练 →'}
              </Button>
            )}
          </article>
        ))}
      </div>
    </Card>
  )
}
