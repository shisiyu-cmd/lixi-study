import { useEffect, useState } from 'react'
import { ResponseField } from '../../components/Answers'
import { Card, ConfirmDialog, SegmentedControl, type ConfirmState } from '../../components/ui'
import { STAGE_LABELS, type StageType } from '../../types'

import { Subjects } from '../shared/Subjects'
import { type Props } from './models'
import { PaperOutline } from './PaperOutline'
import { QuestionEditor } from './QuestionEditor'
import { TemplateBar } from './TemplateBar'
import { useEditor } from './useEditor'
export function Builder(props: Props) {
  const initialStage: StageType =
    props.pendingCheckpoint?.doc_type === 'template_draft' &&
    (props.pendingCheckpoint.stage === 'junior' || props.pendingCheckpoint.stage === 'senior')
      ? props.pendingCheckpoint.stage
      : props.students[0]?.stage || 'senior'
  const [stage, stageSet] = useState<StageType>(initialStage),
    [modified, modify] = useState(false),
    [pendingConfirm, setPendingConfirm] = useState<ConfirmState>(null)
  useEffect(() => {
    const cp = props.pendingCheckpoint
    if (cp?.doc_type === 'template_draft' && (cp.stage === 'junior' || cp.stage === 'senior') && cp.stage !== stage) {
      stageSet(cp.stage)
    }
  }, [props.pendingCheckpoint, stage])
  const guardDiscard = (onOk: () => void) => {
    if (!modified) {
      onOk()
      return
    }
    setPendingConfirm({
      danger: true,
      title: '放弃未保存修改？',
      message: '当前试卷修改尚未保存，切换后会丢失未保存内容。',
      onConfirm: onOk,
    })
  }
  return (
    <>
      <ConfirmDialog state={pendingConfirm} onClose={() => setPendingConfirm(null)} />
      <div className="flex flex-wrap items-center gap-2.5 justify-between">
        <Subjects
          value={props.subject}
          options={props.options}
          change={(s) => {
            if (s !== props.subject) guardDiscard(() => props.change(s))
          }}
        />
        <SegmentedControl
          label="学段"
          value={stage}
          options={(['junior', 'senior'] as const).map((s) => ({ value: s, label: STAGE_LABELS[s] }))}
          change={(s) => {
            if (stage !== s) guardDiscard(() => stageSet(s))
          }}
        />
      </div>
      <Editor
        {...props}
        key={stage + props.subject}
        stage={stage}
        dirty={(v) => {
          modify(v)
          props.dirty(v)
        }}
      />
    </>
  )
}

function Editor(props: Props & { stage: StageType }) {
  const model = useEditor(props)
  const { confirmDlg, setConfirmDlg, preview, doc, busy } = model
  return (
    <div className="space-y-4">
      <ConfirmDialog state={confirmDlg} onClose={() => setConfirmDlg(null)} />
      <TemplateBar {...model} />
      <div className="grid items-start gap-4 lg:grid-cols-[260px_minmax(0,1fr)]" inert={busy}>
        <PaperOutline {...model} />{' '}
        {preview ? (
          <Card>
            <h2>{doc.title || '未命名试卷'}</h2>
            {doc.items.map((it, i) => (
              <div key={i} className="border-t border-slate-100 pt-4 space-y-3">
                <ResponseField item={it} i={i} disabled value="" change={() => {}} />
              </div>
            ))}
          </Card>
        ) : (
          <QuestionEditor {...model} />
        )}
      </div>
    </div>
  )
}
