import { Plus, Save } from 'lucide-react'
import { Button, Card, Hint, Input, Select } from '../../components/ui'
import { action } from '../../lib/api'

import { blank } from './models'
import type { useEditor } from './useEditor'
export function TemplateBar(model: ReturnType<typeof useEditor>) {
  const {
    stage,
    subject,
    doc,
    modified,
    rev,
    bump,
    bank,
    saved,
    index,
    busy,
    setConfirmDlg,
    nodes,
    replace,
    run,
    save,
    checkpointNotice,
  } = model

  return (
    <>
      <Card>
        <div className="flex flex-wrap items-center gap-2.5 justify-between">
          <h2>我的模板</h2>
          <div className="flex flex-wrap items-center gap-2.5">
            <Select
              aria-label="打开模板"
              value={doc.id || 0}
              onChange={(e) => {
                const m = saved.data?.find((item) => item.id === Number(e.target.value))
                if (!m) return
                if (modified) {
                  setConfirmDlg({
                    danger: true,
                    title: '放弃未保存修改？',
                    message: '切换其他模板将丢失当前未保存的编辑内容。',
                    onConfirm: () => replace(m),
                  })
                  return
                }
                replace(m)
              }}
            >
              <option value={0} disabled>
                选择已保存的试卷
              </option>
              {saved.data?.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.title} · 第 {m.version} 版 · #{m.id}
                </option>
              ))}
            </Select>
            <Button
              variant="secondary"
              disabled={busy}
              onClick={() => {
                const reset = () => replace({ stage, subject, title: '', version: 0, items: [blank(0)] })
                if (modified) {
                  setConfirmDlg({
                    danger: true,
                    title: '新建空白试卷？',
                    message: '当前修改尚未保存，确定放弃并新建？',
                    onConfirm: reset,
                  })
                  return
                }
                reset()
              }}
            >
              <Plus size={16} />
              新建试卷
            </Button>
            {doc.id && (
              <Button
                variant="ghost"
                size="sm"
                disabled={busy}
                onClick={() =>
                  setConfirmDlg({
                    danger: true,
                    title: '归档模板',
                    message: '归档当前模板并放弃未保存的修改？已派发的试卷将完整保留。',
                    onConfirm: () =>
                      run(async () => {
                        await action('/templates/' + doc.id + '/archive')
                        replace({ stage, subject, title: '', version: 0, items: [blank(0)] })
                        bump(rev + 1)
                      }),
                  })
                }
              >
                归档
              </Button>
            )}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <Input
            className="w-full sm:flex-1"
            aria-label="试卷名称"
            maxLength={100}
            placeholder="试卷名称，如「周五 · 运动学随堂练习」"
            value={doc.title}
            onChange={(e) => replace({ ...doc, title: e.target.value }, true, index)}
          />
          <Hint>{modified ? '有未保存的修改' : doc.id ? '第 ' + doc.version + ' 版' : '新试卷'}</Hint>
          {doc.id && (
            <Button variant="secondary" disabled={busy} onClick={() => save(true)}>
              另存为新卷
            </Button>
          )}
          <Button
            variant="primary"
            disabled={busy || !nodes.length || (!modified && !!doc.id)}
            onClick={() => save()}
          >
            <Save size={16} />
            保存模板
          </Button>
        </div>

        {checkpointNotice && (
          <div role="status" className="rounded-xl border border-teal-200 bg-teal-50/70 px-3 py-1.5 text-xs text-teal-900">
            {checkpointNotice}
          </div>
        )}
        {(bank.error || saved.error) && <p role="alert">{bank.error || saved.error}</p>}
      </Card>
    </>
  )
}
