import { useData } from '../shared/useData'
export function ExamStats({ id }: { id: number }) {
  const { data } = useData<{
    count: number
    alpha: number | null
    items: { number: number; p: number; d: number | null; choices: Record<string, number> }[]
  }>('/analytics/exams/' + id)
  return (
    <details>
      <summary>整班逐题分析 · 已确认 {data?.count || 0} 份</summary>
      <p>信度 α　{data?.alpha ?? '样本不足或总分无差异'}</p>
      {data?.items.map((i) => (
        <p key={i.number}>
          第 {i.number} 题　得分率 {Math.round(i.p * 100)}%　区分度 {i.d ?? '—'}　
          {Object.entries(i.choices)
            .map(([k, v]) => '误选 ' + k + ' ' + v + ' 人')
            .join('　')}
        </p>
      ))}
    </details>
  )
}
