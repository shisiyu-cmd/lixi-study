import { useState } from 'react'
import { Attach, ResponseField, submitEntry } from '../../components/Answers'
import { Button, ConfirmDialog, type ConfirmState } from '../../components/ui'

import type { Paper } from '../exam-studio/models'
import { useData } from '../shared/useData'
export function Entry({ id, done }: { id: number; done: (message: string) => void }) {
  const { data, error } = useData<Paper>('/papers/' + id)
  const [values, fill] = useState<Record<number, string>>({}),
    [files, attach] = useState<File[]>([]),
    [msg, note] = useState(''),
    [busy, wait] = useState(false),
    [confirmDlg, setConfirmDlg] = useState<ConfirmState>(null)
  if (!data) return <p>{error || '加载试卷中…'}</p>
  const answers = data.items.map((_, i) => values[i] || '')
  function submit() {
    setConfirmDlg({
      title: '确认代交试卷',
      message: '确定为 ' + data!.name + ' 代交本卷？空白题按未作答记录，学生将无法再次提交。',
      onConfirm: async () => {
        wait(true)
        try {
          const sub = await submitEntry(id, answers, files)
          done(sub.status === 'confirmed' ? '代录成功，成绩已确认。' : '已代录，请继续复核解答题。')
        } catch (e) {
          note((e as Error).message)
        } finally {
          wait(false)
        }
      },
    })
  }
  return (
    <div className="border border-teal-100 bg-teal-50/30 p-4 rounded-xl grid gap-4 min-w-0">
      <ConfirmDialog state={confirmDlg} onClose={() => setConfirmDlg(null)} />
      <b>录入 {data.name} 的纸笔作答</b>
      {data.items.map((q, i) => (
        <div className="border-t border-slate-100 pt-4 space-y-2" key={i}>
          <ResponseField item={q} i={i} value={answers[i]} change={(v) => fill({ ...values, [i]: v })} />
        </div>
      ))}
      <Attach pick={attach} />
      {msg && <p role="alert">{msg}</p>}
      <Button variant="primary" disabled={busy} onClick={submit}>
        确认代录并提交
      </Button>
    </div>
  )
}
