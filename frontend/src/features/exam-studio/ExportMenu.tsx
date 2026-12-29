import { Archive, CheckCircle2, Download, FileSpreadsheet, FileText, Loader2, Printer, ShieldCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Button, Modal, Select } from '../../components/ui'
import { request } from '../../lib/api'
import type { Paper } from './models'
import { layouts, paperPath, paperSpec, spacings, type Layout, type SpacingMode } from './paperSpecs'

interface PreflightMeta {
  revision: string
  page_count: number
  sheet_count: number
}

interface Props {
  paper?: Paper
  omr: boolean
  activeLayout: Layout
  activeSpacing: SpacingMode
  download: string
  externalOpen?: boolean
  onExternalOpenChange?: (open: boolean) => void
  onDownload: (kind: string, layout?: Layout, expectedRevision?: string, spacing?: SpacingMode) => Promise<void>
  onJumpToQuestion?: (index: number) => void
}

export function ExportMenu({
  paper,
  activeLayout,
  activeSpacing,
  download,
  externalOpen,
  onExternalOpenChange,
  onDownload,
  onJumpToQuestion,
  omr,
}: Props) {
  const [localOpen, setLocalOpen] = useState(false)
  const open = externalOpen !== undefined ? externalOpen : localOpen
  const setOpen = (next: boolean) => {
    setLocalOpen(next)
    onExternalOpenChange?.(next)
  }
  const [wordLayout, choose] = useState<Layout>(activeLayout)
  const [preflightLoading, setPreflightLoading] = useState(false)
  const [preflight, setPreflight] = useState<{
    student?: PreflightMeta
    sheet?: PreflightMeta
    key?: PreflightMeta
    error?: string
  }>({})

  const name = layouts.find((l) => l.value === activeLayout)?.label
  const spacingName = spacings.find((s) => s.value === activeSpacing)?.label || '留白作答'
  const spec = paperSpec(activeLayout)

  useEffect(() => {
    if (!open || !paper) return
    let alive = true
    choose(activeLayout)
    setPreflightLoading(true)
    const root = '/api/v1' + paperPath(paper)
    Promise.allSettled([
      request<PreflightMeta>(`${root}/preview-meta?kind=student&layout=${activeLayout}&spacing=${activeSpacing}`),
      request<PreflightMeta>(`${root}/preview-meta?kind=sheet&layout=${activeLayout}&spacing=${activeSpacing}`),
      request<PreflightMeta>(`${root}/preview-meta?kind=key&layout=${activeLayout}&spacing=${activeSpacing}`),
    ])
      .then(([s, sh, k]) => {
        if (!alive) return
        const firstErr =
          s.status === 'rejected'
            ? (s.reason instanceof Error ? s.reason.message : String(s.reason))
            : k.status === 'rejected'
              ? (k.reason instanceof Error ? k.reason.message : String(k.reason))
              : sh.status === 'rejected'
                ? (sh.reason instanceof Error ? sh.reason.message : String(sh.reason))
                : undefined
        setPreflight({
          student: s.status === 'fulfilled' ? s.value : undefined,
          sheet: sh.status === 'fulfilled' ? sh.value : undefined,
          key: k.status === 'fulfilled' ? k.value : undefined,
          error: firstErr,
        })
      })
      .finally(() => {
        if (alive) setPreflightLoading(false)
      })
    return () => {
      alive = false
    }
  }, [open, paper?.id, paper?.revision, activeLayout, activeSpacing])

  function save(kind: string, layout?: Layout) {
    const rev =
      layout === activeLayout
        ? kind === 'student'
          ? preflight.student?.revision
          : kind === 'sheet'
            ? preflight.sheet?.revision
            : kind === 'key'
              ? preflight.key?.revision
              : undefined
        : undefined
    setOpen(false)
    void onDownload(kind, layout, rev, activeSpacing)
  }

  return (
    <>
      <Button
        variant="primary"
        size="sm"
        type="button"
        loading={!!download}
        onClick={() => {
          choose(activeLayout)
          setOpen(true)
        }}
      >
        <Download size={15} />
        {download ? '正在导出…' : '印前检查 / 导出'}
      </Button>
      <Modal open={open} title={`印前检查与规范导出（${name} · ${spacingName}）`} onClose={() => setOpen(false)} width="max-w-xl">
        {paper && (
          <div className="mb-4 rounded-2xl border border-teal-200/80 bg-teal-50/50 p-3.5 space-y-2 text-xs">
            <div className="flex items-center justify-between gap-2 font-semibold text-teal-950">
              <span className="inline-flex items-center gap-1.5">
                <ShieldCheck className="w-4 h-4 text-teal-700" />
                印前核对清单 · {paper.title}（{paper.items.length} 题 · 总分 {paper.total} 分）
              </span>
              {paper.revision ? (
                <span className="font-mono text-[11px] px-2 py-0.5 rounded-full bg-white border border-teal-200 text-teal-800">
                  v{paper.revision}
                </span>
              ) : null}
            </div>
            {preflightLoading ? (
              <div className="flex items-center gap-1.5 text-slate-600">
                <Loader2 className="w-3.5 h-3.5 animate-spin text-teal-700" />
                正在核对当前纸张规格的真实 PDF 页数与内容指纹…
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <div className="rounded-xl bg-white border border-slate-200/80 p-2.5">
                  <div className="text-slate-500">学生试卷（不含答案）</div>
                  <div className="font-semibold text-slate-900 mt-0.5 tabular-nums">
                    {preflight.student
                      ? `${preflight.student.page_count} 面 · 双面 ${preflight.student.sheet_count} 张 ${spec.name}`
                      : '—'}
                  </div>
                </div>
                <div className="rounded-xl bg-white border border-slate-200/80 p-2.5">
                  <div className="text-slate-500">配套答题卡（独立计纸）</div>
                  <div className="font-semibold text-slate-900 mt-0.5 tabular-nums">
                    {preflight.sheet
                      ? `${preflight.sheet.page_count} 面 · 双面 ${preflight.sheet.sheet_count} 张 ${spec.name}`
                      : '—'}
                  </div>
                </div>
                <div className="rounded-xl bg-white border border-slate-200/80 p-2.5">
                  <div className="text-slate-500">教师解析（含答案）</div>
                  <div className="font-semibold text-slate-900 mt-0.5 tabular-nums">
                    {preflight.key
                      ? `${preflight.key.page_count} 面 · 双面 ${preflight.key.sheet_count} 张 ${spec.name}`
                      : '—'}
                  </div>
                </div>
              </div>
            )}
            {preflight.error && (() => {
              const qMatch = preflight.error.match(/第\s*(\d+)\s*题/)
              const badQ = qMatch ? Number(qMatch[1]) : null
              const canJump = Boolean(onJumpToQuestion && badQ && paper && badQ >= 1 && badQ <= paper.items.length)
              return (
                <div
                  role="alert"
                  className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800 flex flex-wrap items-center justify-between gap-2"
                >
                  <span>排版检查提示：{preflight.error}</span>
                  {canJump && badQ != null && (
                    <Button
                      variant="primary"
                      size="sm"
                      type="button"
                      onClick={() => {
                        setOpen(false)
                        onJumpToQuestion?.(badQ - 1)
                      }}
                    >
                      定位到第 {badQ} 题
                    </Button>
                  )}
                </div>
              )
            })()}
            <div className="flex items-center gap-1.5 text-[11px] text-teal-800">
              <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
              <span>
                导出时将自动校验内容指纹，保证落盘 PDF 与真页预览版本一致。
                {spec.wide ? 'A3 横向双栏按正面 1–2 版、背面 3–4 版顺序排布。' : 'A4 竖版按顺序单/双面打印。'}
              </span>
            </div>
          </div>
        )}

        <div className="grid gap-2 sm:grid-cols-2">
          <Button variant="primary" onClick={() => save('student', activeLayout)}>
            <Printer size={15} />
            学生试卷 PDF（无答案）
          </Button>
          <Button onClick={() => save('sheet', activeLayout)}>
            <FileText size={15} />
            配套答题卡 PDF（{spec.name}）
          </Button>
          <Button onClick={() => save('key', activeLayout)}>教师解析 PDF（含答案）</Button>
          <Button onClick={() => save('zip_student', activeLayout)}>
            <Archive size={15} />
            {paper && paper.mode !== 'draft' ? '全班学生打印包 ZIP（无答案）' : '学生打印包 ZIP（无答案）'}
          </Button>
          <Button className="sm:col-span-2" onClick={() => save('zip', activeLayout)}>
            <Archive size={15} />
            打包完整资料 ZIP（含学生卷 + 教师解析 + 答题卡）
          </Button>
        </div>
        <p className="mt-2 text-xs text-slate-500">
          「学生打印包 ZIP」按姓名与学号打包学生卷和答题卡且不含答案，可直接发打印室；「完整资料 ZIP」含教师解析，请勿直接发送学生。
        </p>
        {omr && (
          <Button className="mt-3" size="sm" onClick={() => save('card')}>
            下载固定版式 OMR 扫描卡（原坐标）
          </Button>
        )}
        <h4 className="mt-5 mb-2 text-sm font-bold">其他纸张规格与可编辑文档</h4>
        <Select
          value={wordLayout}
          aria-label="其他导出规格"
          className="w-full"
          onChange={(e) => choose(e.target.value as Layout)}
        >
          {layouts.map((l) => (
            <option key={l.value} value={l.value}>
              {l.label}
            </option>
          ))}
        </Select>
        <div className="grid gap-2 mt-3 sm:grid-cols-2">
          <Button size="sm" onClick={() => save('student', wordLayout)}>
            学生试卷 PDF
          </Button>
          <Button size="sm" onClick={() => save('key', wordLayout)}>
            教师解析 PDF
          </Button>
          <Button size="sm" onClick={() => save('sheet', wordLayout)}>
            {paperSpec(wordLayout).name} 答题卡 PDF
          </Button>
          <Button size="sm" onClick={() => save('word', wordLayout)}>
            学生试卷 Word
          </Button>
          <Button size="sm" onClick={() => save('answers', wordLayout)}>
            教师解析 Word
          </Button>
          <Button size="sm" onClick={() => save('spec')}>
            <FileSpreadsheet size={14} />
            双向细目表 Excel
          </Button>
        </div>
      </Modal>
    </>
  )
}
