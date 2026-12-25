import { useData } from '../shared/useData'

type VariantStat = {
  family_id: string
  sample_size: number
  p: number
  choices: Record<string, number>
}

type ExamStatItem = {
  number: number
  slot_id?: string
  family_id?: string | null
  same_question?: boolean
  mixed_versions?: boolean
  variant_count?: number
  sample_size?: number
  p: number | null
  d: number | null
  choices: Record<string, number>
  variants?: VariantStat[]
  notice?: string
}

export function ExamStats({ id }: { id: number }) {
  const { data } = useData<{
    count: number
    alpha: number | null
    homogeneous?: boolean
    mixed_slots?: number
    items: ExamStatItem[]
  }>('/analytics/exams/' + id)
  return (
    <details>
      <summary>
        整班逐题分析 · 已确认 {data?.count || 0} 份
        {data?.mixed_slots ? ` · 含 ${data.mixed_slots} 个多版本题位（已分题统计）` : ''}
      </summary>
      <p>
        信度 α　{data?.alpha ?? (data?.mixed_slots ? '存在个性化/换题题位，不合并整卷 α' : '样本不足或总分无差异')}
      </p>
      {data?.items.map((i) =>
        i.mixed_versions ? (
          <div key={i.number} className="my-1.5 rounded-lg border border-amber-200 bg-amber-50/70 px-2.5 py-1.5 text-xs">
            <p className="font-medium text-amber-950">
              第 {i.number} 题 · 共 {i.variant_count} 种不同问法（{i.sample_size} 人，不合并选项分布）
            </p>
            {i.variants?.map((v, idx) => (
              <p key={v.family_id} className="text-slate-700 mt-0.5">
                问法 {idx + 1}（{v.sample_size} 人）　得分率 {Math.round(v.p * 100)}%　
                {Object.entries(v.choices || {})
                  .map(([k, cnt]) => '误选 ' + k + ' ' + cnt + ' 人')
                  .join('　')}
              </p>
            ))}
          </div>
        ) : (
          <p key={i.number}>
            第 {i.number} 题　得分率 {i.p != null ? Math.round(i.p * 100) + '%' : '—'}　区分度 {i.d ?? '—'}　
            {Object.entries(i.choices || {})
              .map(([k, v]) => '误选 ' + k + ' ' + v + ' 人')
              .join('　')}
          </p>
        ),
      )}
    </details>
  )
}
