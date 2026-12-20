import { ChevronLeft, ChevronRight, Eye, EyeOff, Lightbulb, Monitor, MonitorOff, ShieldCheck } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Button, Modal } from '../components/ui'
import { MathText } from '../components/MathText'
import { api } from '../lib/api'
import {
  closePresentationWindow,
  hasNativeWebView,
  isPresentationWindowOpen,
  syncPresentationSlide,
} from './bridge'
import { STAGE_LABELS, SUBJECT_META } from '../types'

type PresentationData = Awaited<ReturnType<typeof api.getPresentation>>

interface Props {
  open: boolean
  paperId: number | null
  isDraft: boolean
  initialIndex?: number
  autoProjectExternal?: boolean
  onClose: () => void
}

export function PresentationModal({
  open,
  paperId,
  isDraft,
  initialIndex = 0,
  autoProjectExternal = false,
  onClose,
}: Props) {
  const [data, setData] = useState<PresentationData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [index, setIndex] = useState(initialIndex)
  const [revealedHints, setRevealedHints] = useState(0)
  const [cleared, setCleared] = useState(false)
  const [externalOpen, setExternalOpen] = useState(() => isPresentationWindowOpen())
  const isDesktop = hasNativeWebView()

  useEffect(() => {
    if (!open || !paperId) return
    let alive = true
    setLoading(true)
    setError('')
    setIndex(initialIndex)
    setRevealedHints(0)
    setCleared(false)
    api
      .getPresentation(paperId, isDraft)
      .then((res) => {
        if (!alive) return
        setData(res)
        setIndex(Math.max(0, Math.min(initialIndex, res.items.length - 1)))
        if (autoProjectExternal && isDesktop) {
          setExternalOpen(true)
        }
      })
      .catch((e) => {
        if (alive) setError(e instanceof Error ? e.message : '加载讲解题面失败')
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [open, paperId, isDraft, initialIndex, autoProjectExternal, isDesktop])

  const current = data?.items[index]

  const pushToExternal = useCallback(
    (forceOpen?: boolean) => {
      if (!isDesktop || !data || !current) return
      if (!forceOpen && !externalOpen) return
      const sm = SUBJECT_META[data.subject]?.label || data.subject
      const stg = STAGE_LABELS[data.stage] || data.stage
      syncPresentationSlide({
        cleared,
        title: data.title,
        subtitle: `${stg} · ${sm}`,
        questionLabel: `第 ${index + 1} / ${data.items.length} 题（${current.points} 分）`,
        stem: current.stem,
        figureSvg: current.figure_svg || undefined,
        figureCaption: current.figure_caption || undefined,
        choices: current.choices,
        subQuestions: current.sub_questions,
        revealedHints: current.scaffolding_hints.slice(0, revealedHints),
      })
    },
    [isDesktop, data, current, externalOpen, cleared, index, revealedHints],
  )

  useEffect(() => {
    if (open && externalOpen && data && current) {
      pushToExternal(false)
    }
  }, [open, externalOpen, data, current, index, revealedHints, cleared, pushToExternal])

  useEffect(() => {
    if (!open || !data) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'ArrowRight' || e.key === 'PageDown') {
        e.preventDefault()
        setIndex((i) => Math.min(data.items.length - 1, i + 1))
        setRevealedHints(0)
      } else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {
        e.preventDefault()
        setIndex((i) => Math.max(0, i - 1))
        setRevealedHints(0)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, data])

  const handleClose = () => {
    if (externalOpen) {
      closePresentationWindow()
      setExternalOpen(false)
    }
    onClose()
  }

  return (
    <Modal open={open} onClose={handleClose} title="课堂讲解模式（脱敏学生题面）" width="max-w-4xl">
      <div className="space-y-4">
        <div className="flex items-center justify-between gap-2 flex-wrap rounded-2xl border border-teal-200/80 bg-teal-50/70 px-3.5 py-2 text-xs text-teal-900">
          <span className="inline-flex items-center gap-1.5 font-medium">
            <ShieldCheck className="w-4 h-4 text-teal-700 shrink-0" />
            已自动剔除标准答案、教师解析、学生姓名与学号，仅展示允许公开的题干、题图与逐步提示。
          </span>
          <div className="flex items-center gap-1.5">
            <Button variant="glass" size="sm" onClick={() => setCleared((c) => !c)}>
              {cleared ? <Eye className="w-3.5 h-3.5" /> : <EyeOff className="w-3.5 h-3.5" />}
              {cleared ? '恢复题面' : '临时清屏'}
            </Button>
            {isDesktop && (
              <Button
                variant={externalOpen ? 'danger' : 'primary'}
                size="sm"
                onClick={() => {
                  if (externalOpen) {
                    closePresentationWindow()
                    setExternalOpen(false)
                  } else {
                    setExternalOpen(true)
                    pushToExternal(true)
                  }
                }}
              >
                {externalOpen ? <MonitorOff className="w-3.5 h-3.5" /> : <Monitor className="w-3.5 h-3.5" />}
                {externalOpen ? '结束副屏投屏' : '投屏到副屏 / 独立窗'}
              </Button>
            )}
          </div>
        </div>

        {loading ? (
          <div className="py-16 text-center text-sm text-slate-500">正在加载脱敏讲解题面…</div>
        ) : error ? (
          <div role="alert" className="py-12 text-center text-sm text-rose-600">
            {error}
          </div>
        ) : data && current ? (
          <>
            <div className="rounded-2xl border border-slate-200/90 bg-white p-6 min-h-[340px] shadow-2xs">
              {cleared ? (
                <div className="h-72 flex flex-col items-center justify-center text-slate-500 space-y-2">
                  <EyeOff className="w-8 h-8 text-slate-300" />
                  <div className="text-base font-semibold text-slate-700">当前已临时清屏</div>
                  <div className="text-xs">点击右上角「恢复题面」继续展示第 {index + 1} 题</div>
                </div>
              ) : (
                <div className="space-y-4">
                  <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-3">
                    <div className="text-sm font-semibold text-slate-900">
                      {data.title}
                      {current.section ? <span className="text-slate-400 font-normal"> · {current.section}</span> : null}
                    </div>
                    <span className="text-xs font-semibold px-3 py-1 rounded-full bg-teal-50 text-teal-800 border border-teal-200/70">
                      第 {index + 1} / {data.items.length} 题 · {current.points} 分
                    </span>
                  </div>

                  <div className="text-base leading-8 text-slate-900">
                    <MathText text={current.stem} />
                  </div>

                  {current.figure_svg && (
                    <div className="flex flex-col items-center py-2">
                      <div
                        className="max-w-[440px] w-full [&_svg]:w-full [&_svg]:h-auto"
                        dangerouslySetInnerHTML={{ __html: current.figure_svg }}
                      />
                      {current.figure_caption && (
                        <div className="text-xs text-slate-500 mt-1">{current.figure_caption}</div>
                      )}
                    </div>
                  )}

                  {current.choices.length > 0 && (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-1">
                      {current.choices.map((ch, ci) => (
                        <div
                          key={ci}
                          className="rounded-xl border border-slate-200/80 bg-slate-50/70 px-4 py-2.5 text-sm text-slate-800"
                        >
                          <span className="font-bold text-teal-700 mr-1.5">{String.fromCharCode(65 + ci)}.</span>
                          <MathText text={ch} />
                        </div>
                      ))}
                    </div>
                  )}

                  {current.sub_questions.length > 0 && (
                    <div className="space-y-2 pt-1">
                      {current.sub_questions.map((sub, si) => (
                        <div
                          key={si}
                          className="rounded-xl border-l-4 border-teal-600 bg-slate-50/70 px-4 py-2.5 text-sm text-slate-800"
                        >
                          <strong className="mr-1.5">{sub.label}</strong>
                          <MathText text={sub.prompt} />
                        </div>
                      ))}
                    </div>
                  )}

                  {revealedHints > 0 && current.scaffolding_hints.length > 0 && (
                    <div className="rounded-2xl border border-teal-200 bg-teal-50/60 p-4 space-y-1.5">
                      <div className="text-xs font-bold text-teal-800">已公开的思路引导</div>
                      {current.scaffolding_hints.slice(0, revealedHints).map((h, hi) => (
                        <div key={hi} className="text-sm text-teal-950">
                          {hi + 1}. <MathText text={h} />
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            <div className="flex items-center justify-between gap-3 flex-wrap">
              <div className="flex items-center gap-1.5">
                <Button
                  variant="glass"
                  size="sm"
                  disabled={index <= 0}
                  onClick={() => {
                    setIndex((i) => Math.max(0, i - 1))
                    setRevealedHints(0)
                  }}
                >
                  <ChevronLeft className="w-4 h-4" />
                  上一题
                </Button>
                <Button
                  variant="glass"
                  size="sm"
                  disabled={index >= data.items.length - 1}
                  onClick={() => {
                    setIndex((i) => Math.min(data.items.length - 1, i + 1))
                    setRevealedHints(0)
                  }}
                >
                  下一题
                  <ChevronRight className="w-4 h-4" />
                </Button>
              </div>

              <div className="flex items-center gap-2">
                {current.scaffolding_hints.length > 0 && (
                  <>
                    <Button
                      variant="glass"
                      size="sm"
                      disabled={revealedHints >= current.scaffolding_hints.length}
                      onClick={() => setRevealedHints((n) => Math.min(current.scaffolding_hints.length, n + 1))}
                    >
                      <Lightbulb className="w-3.5 h-3.5 text-teal-700" />
                      展示下一条提示（{revealedHints}/{current.scaffolding_hints.length}）
                    </Button>
                    {revealedHints > 0 && (
                      <Button variant="ghost" size="sm" onClick={() => setRevealedHints(0)}>
                        收起提示
                      </Button>
                    )}
                  </>
                )}
              </div>
            </div>
          </>
        ) : null}
      </div>
    </Modal>
  )
}
