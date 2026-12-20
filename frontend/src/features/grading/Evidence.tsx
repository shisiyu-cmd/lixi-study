import { useEffect, useState } from 'react'
import { CropFigure, VectorFigure } from '../../components/FigureBox'
import { Button, Hint } from '../../components/ui'
import { authorized } from '../../lib/api'
import { type QuestionRecord } from '../../types'

export function Evidence({ q, id, hideCrop = false }: { q: QuestionRecord; id: number; hideCrop?: boolean }) {
  return (
    <>
      {!hideCrop && q.crop && <CropFigure submissionId={id} questionId={q.id} />}
      {!hideCrop && !q.crop && q.figure_svg && (
        <VectorFigure svg={q.figure_svg} caption={q.figure_caption || q.figure_desc} />
      )}
      {q.rubric?.map((r, i) => {
        const awarded =
          typeof r.score === 'number'
            ? r.score
            : r.status === 'hit'
              ? r.points
              : r.status === 'partial'
                ? Number((r.points / 2).toFixed(1))
                : 0
        return (
          <p key={i} className={r.status === 'hit' ? 'text-emerald-700' : 'text-sky-800'}>
            {r.status === 'hit' ? '✓' : r.status === 'miss' ? '×' : r.status === 'pending' ? '待阅' : '部分'}{' '}
            {r.name}　{r.status === 'pending' ? r.points : awarded + '/' + r.points} 分　
            {r.evidence}
          </p>
        )
      })}
    </>
  )
}
export function PageImage({ id, index, question }: { id: number; index: number; question?: number }) {
  const [url, set] = useState('')
  const [clean, setClean] = useState(false)
  useEffect(() => {
    let active = true,
      src = ''
    const endpoint =
      !question && clean
        ? '/api/v1/submissions/' + id + '/pages/' + (index + 1) + '/clean'
        : '/api/v1/submissions/' + id + '/pages/' + index + (question ? '?question=' + question : '')
    authorized(endpoint)
      .then((r) => r.blob())
      .then((blob) => {
        if (active) {
          src = URL.createObjectURL(blob)
          set(src)
        }
      })
      .catch(() => set('error'))
    return () => {
      active = false
      if (src) URL.revokeObjectURL(src)
    }
  }, [id, index, question, clean])
  return url === 'error' ? (
    <p>无法加载原卷</p>
  ) : url ? (
    <div className="space-y-2">
      {!question && (
        <div className="flex flex-wrap items-center gap-2.5">
          <Button variant="secondary" size="sm" type="button" onClick={() => setClean((c) => !c)}>
            {clean ? '切换回原卷手写图' : '去手写还原空白题'}
          </Button>
          {clean && <Hint>已自动擦除红笔/蓝笔手写标记，便于重做</Hint>}
        </div>
      )}
      <a href={url} target="_blank" rel="noreferrer">
        <img className="rounded-md" src={url} alt={'原卷第 ' + (index + 1) + ' 页'} />
      </a>
    </div>
  ) : null
}
