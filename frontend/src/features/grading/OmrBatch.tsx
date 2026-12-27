import { useState } from 'react'
import { RubricEditor, marks } from '../../components/Answers'
import { MathText } from '../../components/MathText'
import { Button, FileDrop, Hint, Input, Select, Skeleton } from '../../components/ui'
import { api, authorized } from '../../lib/api'
import { type SubmissionDetail } from '../../types'

import { Evidence, PageImage } from '../grading/Evidence'
export function OmrBatch({ changed }: { changed: () => void }) {
  const [messages, set] = useState<string[]>([]),
    [busy, wait] = useState(false),
    [queue, load] = useState<SubmissionDetail[]>([])
  const [reviewLoading, setReviewLoading] = useState(false)
  const [checked, setChecked] = useState(false)
  const [number, filter] = useState('')
  async function refresh() {
    const records = await api.listSubmissions({ status_filter: 'review_needed' })
    const rows = await Promise.all(records.map((s) => api.getSubmissionDetail(s.id)))
    load(rows)
    filter('')
    setChecked(true)
  }
  async function upload(files: File[]) {
    const data = new FormData()
    for (const f of files) data.append('files', f)
    set([])
    wait(true)
    try {
      const res = await authorized('/api/v1/omr', { method: 'POST', body: data })
      const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader()
      let buf = ''
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buf += value
        const parts = buf.split('\n\n')
        buf = parts.pop() || ''
        for (const p of parts) {
          const m = JSON.parse(p.slice(6))
          set((old) => [...old, m.file + ' · ' + m.message])
        }
      }
      await refresh()
      changed()
    } catch (e) {
      set([(e as Error).message])
    } finally {
      wait(false)
    }
  }
  const items = queue.flatMap((s) =>
    s.questions.filter((q) => !q.teacher_verified && (q.appeal || q.confidence < 0.8)).map((q) => ({ q, s })),
  )
  return (
    <section className="grid min-w-0 gap-4">
      <div className="flex flex-wrap items-center gap-2.5 justify-between">
        <h2>整班答题卡回扫</h2>
        <Button
          variant="secondary"
          disabled={busy}
          loading={reviewLoading}
          onClick={async () => {
            setReviewLoading(true)
            set([])
            try {
              await refresh()
            } catch (e) {
              set([(e as Error).message])
            } finally {
              setReviewLoading(false)
            }
          }}
        >
          按题复核
        </Button>
      </div>
      <Hint>上传出卷中心生成的 OMR 识别卡照片。每张支持 1 至 40 道四选项单选或多选题。竖向正放，保留二维码和四角黑块。每次最多 100 张。</Hint>
      <FileDrop
        label="上传 OMR 识别卡"
        accept="image/png,image/jpeg,image/webp"
        choose={upload}
        disabled={busy || reviewLoading}
      />
      {busy && <Skeleton label="正在识别答题卡" />}
      {messages.length > 0 && (
        <div className="rounded-lg bg-slate-50 text-sm text-slate-700 p-3.5 max-h-48 overflow-auto">
          {messages.map((m, i) => (
            <p key={i}>{m}</p>
          ))}
        </div>
      )}
      {checked && !reviewLoading && !items.length && <Hint>目前没有需要按题复核的异常或申诉。</Hint>}
      {items.length > 0 && (
        <>
          <div className="flex flex-wrap items-center gap-2.5">
            异常与申诉 · {items.length} 题
            <Select aria-label="选择题号" value={number} onChange={(e) => filter(e.target.value)}>
              <option value="">全部题号</option>
              {[...new Set(items.map((i) => i.q.question_no))].map((n) => (
                <option value={n} key={n}>
                  第 {n} 题
                </option>
              ))}
            </Select>
          </div>
          <div className="grid lg:grid-cols-2 gap-4">
            {items
              .filter((i) => !number || i.q.question_no === number)
              .map(({ q, s }) => (
                <form
                  className="border-t border-slate-100 pt-4 space-y-2"
                  key={q.id}
                  onSubmit={async (e) => {
                    e.preventDefault()
                    try {
                      await api.reviewSubmission(s.id, {
                        expected_review_version: s.review_version,
                        questions: [
                          {
                            ...q,
                            marks: marks(q, s),
                            obtained_score:
                              s.parser_provider === 'rubric' && q.rubric?.length
                                ? q.obtained_score
                                : Number(new FormData(e.currentTarget).get('score')),
                            error_type: q.error_type || null,
                            teacher_verified: true,
                          },
                        ],
                        confirm: true,
                      })
                      filter('')
                      await refresh()
                      changed()
                    } catch (e) {
                      set([(e as Error).message])
                    }
                  }}
                >
                  <b>
                    {s.student_name} · {s.exam_title} · 第 {q.question_no} 题
                  </b>
                  <p>
                    <MathText text={q.stem_latex} />
                  </p>
                  <p>{q.student_answer_summary}</p>
                  {s.parser_provider === 'rubric' && q.rubric?.length ? (
                    <RubricEditor
                      q={q}
                      change={(patch) =>
                        load((old) =>
                          old.map((row) =>
                            row.id === s.id
                              ? {
                                  ...row,
                                  questions: row.questions.map((item) =>
                                    item.id === q.id ? { ...item, ...patch } : item,
                                  ),
                                }
                              : row,
                          ),
                        )
                      }
                    />
                  ) : (
                    <Evidence id={s.id} q={q} />
                  )}
                  {q.appeal && <p className="text-sky-800">申诉 · {q.appeal}</p>}
                  {s.raw_images.length > 0 && (
                    <details>
                      <summary>查看原卷</summary>
                      {s.raw_images.map((_, i) => (
                        <PageImage key={i} id={s.id} index={i} />
                      ))}
                    </details>
                  )}
                  <div className="flex flex-wrap items-center gap-2.5">
                    {!(s.parser_provider === 'rubric' && q.rubric?.length) && (
                      <>
                        <Input
                          aria-label="复核分数"
                          type="number"
                          name="score"
                          step="any"
                          min={0}
                          max={q.max_score}
                          required
                          defaultValue={q.obtained_score}
                          onFocus={(e) => e.target.select()}
                        />{' '}
                        / {q.max_score}
                      </>
                    )}
                    <Button variant="primary">确认 ↵</Button>
                  </div>
                </form>
              ))}
          </div>
        </>
      )}
      {queue.length > 0 && !items.length && <Hint>没有低置信度或申诉题，可在下方复核整卷。</Hint>}
    </section>
  )
}
