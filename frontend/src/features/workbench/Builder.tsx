import { PanelLeftOpen } from 'lucide-react'
import { useEffect, useState } from 'react'
import { ResponseField } from '../../components/Answers'
import { Button, Card, ConfirmDialog, SegmentedControl, type ConfirmState } from '../../components/ui'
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
  const { confirmDlg, setConfirmDlg, preview, view, doc, sum, busy } = model
  const [outlineFolded, setOutlineFolded] = useState<boolean>(() => {
    try {
      return localStorage.getItem('lixi_builder_outline_collapsed') === '1'
    } catch {
      return false
    }
  })
  const toggleOutline = (next: boolean) => {
    setOutlineFolded(next)
    try {
      localStorage.setItem('lixi_builder_outline_collapsed', next ? '1' : '0')
    } catch {
      // ignore storage errors
    }
  }
  return (
    <div className="space-y-3">
      <ConfirmDialog state={confirmDlg} onClose={() => setConfirmDlg(null)} />
      <TemplateBar {...model} />
      <div
        className={`grid items-start transition-[grid-template-columns,gap] duration-200 ease-[cubic-bezier(0.22,1,0.36,1)] ${
          outlineFolded
            ? 'grid-cols-1 gap-0'
            : 'gap-4 lg:grid-cols-[268px_minmax(0,1fr)]'
        }`}
        inert={busy}
      >
        {!outlineFolded && (
          <PaperOutline {...model} onCollapse={() => toggleOutline(true)} />
        )}
        <div className="min-w-0 space-y-3">
          {outlineFolded && (
            <div className="no-print flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#d5dfe9] bg-white px-3 py-1.5 text-xs select-none">
              <div className="flex items-center gap-2.5 min-w-0">
                <Button
                  variant="glass"
                  size="sm"
                  type="button"
                  aria-label="展开题目清单栏"
                  title="展开左侧题目清单与派发栏"
                  onClick={() => toggleOutline(false)}
                >
                  <PanelLeftOpen className="w-4 h-4 text-teal-700" strokeWidth={1.85} />
                  <span>展开题目清单</span>
                </Button>
                <span className="text-slate-500 tabular-nums">
                  {doc.items.length} 题 · 共 {sum} 分
                </span>
              </div>
              <Button variant="ghost" size="sm" type="button" onClick={() => view(!preview)}>
                {preview ? '返回编辑' : '预览学生卷'}
              </Button>
            </div>
          )}
          {preview ? (
            <Card>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2>{doc.title || '未命名试卷'}</h2>
                {!outlineFolded && (
                  <Button variant="glass" size="sm" type="button" onClick={() => view(false)}>
                    返回编辑
                  </Button>
                )}
              </div>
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
    </div>
  )
}
