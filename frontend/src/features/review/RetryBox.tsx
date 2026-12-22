import { useState } from 'react'
import { Button, Input, Notice } from '../../components/ui'
import { action } from '../../lib/api'

export function RetryBox({ id, changed }: { id: number; changed: () => void }) {
  const [answer, fill] = useState(''),
    [msg, show] = useState(''),
    [busy, wait] = useState(false)
  return (
    <form
      className="space-y-2"
      onSubmit={async (e) => {
        e.preventDefault()
        wait(true)
        try {
          const r = await action<{ correct: boolean; error: string; solution: string; next: string | null }>(
            '/questions/' + id + '/retry',
            { answer },
          )
          show(
            (r.correct ? '答对了' : r.error + ' · ' + r.solution) +
              (r.next ? '　下次复习 ' + r.next : '　已完成本轮复习') +
              '。原卷成绩保留。',
          )
          changed()
        } catch (e) {
          show((e as Error).message)
        } finally {
          wait(false)
        }
      }}
    >
      <div className="flex flex-wrap items-center gap-2.5">
        <Input
          maxLength={240}
          aria-label="重做答案"
          placeholder="先试着独立作答"
          value={answer}
          onChange={(e) => fill(e.target.value)}
        />
        <Button variant="secondary" disabled={!answer.trim() || busy}>
          重做判分
        </Button>
      </div>
      <p className="text-xs text-slate-500">到期答对按“已掌握”排期，提前答对不延后复习。答错按“没记住”重新安排。</p>
      {msg && <Notice message={msg} />}
    </form>
  )
}
