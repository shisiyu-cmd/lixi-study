import { useState } from 'react'
import { Button, Input, Modal, useToast } from '../../components/ui'
import { api, request } from '../../lib/api'
import type { SubmissionDetail } from '../../types'

type Props = {
  sub: SubmissionDetail
  disabled?: boolean
  onRefresh: () => void
  onWithdraw: () => void
  onSupplement: (updated: SubmissionDetail) => void
}

export function ReviewActions({ sub, disabled, onRefresh, onWithdraw, onSupplement }: Props) {
  const [action, setAction] = useState<'withdraw' | 'reopen' | 'repair-rubric' | null>(null)
  const [adding, setAdding] = useState(false)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const toast = useToast()
  const withdrawing = action === 'withdraw'
  const repairing = action === 'repair-rubric'
  const gaps = sub.parser_provider === 'rubric' ? sub.questions.flatMap(q => {
    const sum = q.rubric?.reduce((n, hit) => n + hit.points, 0)
    return sum != null && q.rubric?.length && sum !== q.max_score
      ? ['第 ' + q.question_no + ' 题采分点合计 ' + sum + ' 分，满分 ' + q.max_score + ' 分'] : []
  }) : []

  function close() {
    setAction(null)
    setReason('')
  }

  async function execute() {
    if (busy || !reason.trim() || !action) return
    setBusy(true)
    try {
      await api.transitionSubmission(sub, action, reason.trim())
      close()
      toast(repairing ? '已重分，请逐项重新评定后再确认。' : withdrawing ? '已撤回，家庭端无法再打开这份答卷。' : '答卷已重开，请核对后重新确认。', 'success')
      if (withdrawing) onWithdraw()
      else onRefresh()
    } catch (err) {
      toast(err instanceof Error ? err.message : '操作失败，请重新加载答卷', 'error')
    } finally {
      setBusy(false)
    }
  }

  async function addQuestion(form: HTMLFormElement) {
    if (busy) return
    const data = new FormData(form)
    const stem = String(data.get('stem')).trim()
    const number = String(data.get('number')).trim()
    if (!number || stem.length < 2) {
      toast('请填写题号和题干。', 'error')
      return
    }
    setBusy(true)
    try {
      const next = await request<SubmissionDetail>('/api/v1/submissions/' + sub.id + '/questions', {
        method: 'POST',
        body: JSON.stringify({
          expected_review_version: sub.review_version,
          question_no: number, stem_latex: stem, max_score: Number(data.get('possible')),
          obtained_score: Number(data.get('earned')), student_answer_summary: data.get('answer') || '见原卷',
        }),
      })
      // Keep unsaved edits to other questions. The version check protects them from concurrent edits.
      onSupplement({ ...next, questions: next.questions.map((row) => sub.questions.find(q => q.id === row.id) ?? row) })
      setAdding(false)
      toast('已补录，请核对各题分数后再确认。', 'success')
    } catch (err) {
      toast(err instanceof Error ? err.message : '补录失败，请检查题号和分数。', 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      {sub.status === 'review_needed' && sub.can_withdraw && (
        <Button variant="secondary" size="sm" disabled={disabled || busy} onClick={() => setAdding(true)}>补录漏题</Button>
      )}
      <Modal open={adding} title="补录未识别的题目" onClose={() => !busy && setAdding(false)}>
        {adding && (
          <form className="space-y-3 text-sm" onSubmit={(e) => { e.preventDefault(); void addQuestion(e.currentTarget) }}>
            <p>{sub.student_name} · {sub.exam_title}</p>
            <label className="block">原题号<Input required name="number" maxLength={30} /></label>
            <label className="block">题干<Input required name="stem" minLength={2} maxLength={3000} /></label>
            <label className="block">学生作答<Input name="answer" placeholder="见原卷" maxLength={1000} /></label>
            <div className="grid grid-cols-2 gap-2">
              <label>该题满分<Input type="number" name="possible" min={0.01} step={0.01} max={1000} required /></label>
              <label>本题得分<Input type="number" name="earned" min={0} step={0.01} max={1000} required /></label>
            </div>
            <Button variant="primary" type="submit" loading={busy}>保存补录</Button>
          </form>
        )}
      </Modal>
      <Button variant="glass" size="sm" disabled={disabled || busy} onClick={onRefresh}>刷新答卷</Button>
      {sub.status === 'confirmed' && (
        <Button variant="secondary" size="sm" disabled={disabled || busy} onClick={() => setAction('reopen')}>
          重开复核
        </Button>
      )}
      {!!gaps.length && <div className="basis-full space-y-1 text-sm text-amber-800">
        {gaps.map(gap => <p key={gap}>{gap}</p>)}
        {sub.status === 'review_needed'
          ? <Button size="sm" variant="secondary" disabled={disabled || busy}
              onClick={() => setAction('repair-rubric')}>按满分重分采分点</Button>
          : <p>若需更正，请先重开复核。</p>}
      </div>}
      {sub.can_withdraw && (
        <Button variant="ghost" size="sm" className="text-rose-700" disabled={disabled || busy}
          onClick={() => setAction('withdraw')}>撤回原卷</Button>
      )}
      <Modal open={!!action} title={repairing ? '重新分配不符的采分点' : withdrawing ? '撤回这份原卷' : '重开已确认的答卷'} onClose={() => !busy && close()}>
        <div className="space-y-4 text-sm">
          <p className="font-semibold">{sub.student_name} · {sub.exam_title}</p>
          <p>{repairing ? '将按原权重和本题满分重分以下题目的采分点。原判分会清空，未保存的编辑将丢失，请逐项重新复核。' : withdrawing
            ? '将从学情和答卷列表移除，停止尚未完成的批改，并收回家庭端在线访问权限。已下载的副本无法收回。原件留存备查。'
            : '答卷将退回待复核，暂时移出正式学情。重新确认后恢复计入。'}</p>
          {repairing && gaps.map(gap => <p key={gap}>{gap}</p>)}
          <Input aria-label="操作原因" placeholder="填写原因，记入操作日志" value={reason} maxLength={300}
            disabled={busy} onChange={(e) => setReason(e.target.value)} />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={close} disabled={busy}>取消</Button>
            <Button variant="primary" disabled={!reason.trim()} loading={busy} onClick={() => void execute()}>
              {repairing ? '确认重分' : withdrawing ? '确认撤回' : '确认重开'}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
