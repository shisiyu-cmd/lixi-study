import { Crop, Eraser, Image as ImageIcon, Loader2, Maximize2, ScanSearch } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { action, authorized } from '../lib/api'
import { Button, Card, Modal, Pressable, Skeleton } from './ui'

export function VectorFigure({
  svg,
  caption,
  badge,
  maxWidthPx,
}: {
  svg: string
  caption?: string | null
  badge?: string
  maxWidthPx?: number
}) {
  const [zoom, setZoom] = useState(false)
  if (!svg || !svg.includes('<svg')) return null
  return (
    <Card
      className="block p-3 space-y-1.5 inline-block max-w-full"
      style={maxWidthPx ? { width: maxWidthPx + 26, maxWidth: '100%' } : undefined}
    >
      <div className="flex items-center justify-between gap-3 text-[11px] text-slate-500">
        <span className="inline-flex items-center gap-1 font-medium text-slate-600">
          <ImageIcon className="w-3.5 h-3.5 text-teal-600" />
          {badge || '题目适配示意图'}
        </span>
        <Pressable
          type="button"
          onClick={() => setZoom(true)}
          className="inline-flex items-center gap-1 text-slate-400 hover:text-slate-700"
        >
          <Maximize2 className="w-3 h-3" />
          放大
        </Pressable>
      </div>
      <div
        className={
          maxWidthPx
            ? 'flex justify-center overflow-x-auto rounded-lg bg-white [&_svg]:block [&_svg]:w-full [&_svg]:h-auto'
            : 'flex justify-center overflow-x-auto rounded-lg bg-white [&_svg]:max-w-full [&_svg]:h-auto'
        }
        dangerouslySetInnerHTML={{ __html: svg }}
      />
      {caption && <div className="text-[11px] text-slate-500 text-center">{caption}</div>}
      <Modal
        open={zoom}
        title={caption || '题目配图放大查看'}
        maxWidth="max-w-2xl"
        onClose={() => setZoom(false)}
      >
        <div
          className="flex justify-center p-2 [&_svg]:w-full [&_svg]:max-w-[560px] [&_svg]:h-auto"
          dangerouslySetInnerHTML={{ __html: svg }}
        />
      </Modal>
    </Card>
  )
}

export function CropFigure({
  initialClean = false,
  submissionId,
  questionId,
  version = 0,
  onRecrop,
}: {
  submissionId: number
  questionId: number
  initialClean?: boolean
  version?: number
  onRecrop?: () => void
}) {
  const [url, setUrl] = useState('')
  const [clean, setClean] = useState(initialClean)
  const [zoom, setZoom] = useState(false)
  const [err, setErr] = useState(false)

  useEffect(() => {
    let active = true
    let objectUrl = ''
    setErr(false)
    authorized(
      `/api/v1/submissions/${submissionId}/pages/0?question=${questionId}${clean ? '&clean=true' : ''}`,
    )
      .then((r) => r.blob())
      .then((blob) => {
        if (active) {
          objectUrl = URL.createObjectURL(blob)
          setUrl(objectUrl)
        }
      })
      .catch(() => {
        if (active) setErr(true)
      })
    return () => {
      active = false
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [submissionId, questionId, clean, version])

  if (err) return null

  return (
    <div className="rounded-xl border border-teal-200/80 bg-teal-50/25 p-3 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <span className="inline-flex items-center gap-1.5 font-semibold text-teal-900">
          <ImageIcon className="w-3.5 h-3.5 text-teal-600" />
          原卷题目与配图切图
        </span>
        <div className="flex items-center gap-2">
          <Button variant="secondary" type="button" onClick={() => setClean((c) => !c)}>
            <Eraser className="w-3 h-3" />
            {clean ? '切回原卷手写' : '去手写看原图'}
          </Button>
          {onRecrop && (
            <Button variant="secondary" type="button" onClick={onRecrop}>
              <Crop className="w-3 h-3" />
              微调框选
            </Button>
          )}
          {url && (
            <Button variant="secondary" type="button" onClick={() => setZoom(true)}>
              <Maximize2 className="w-3 h-3" />
              放大
            </Button>
          )}
        </div>
      </div>
      {url ? (
        <Pressable type="button" onClick={() => setZoom(true)} className="block w-full text-left">
          <img
            src={url}
            alt="原卷题目配图"
            className="max-h-64 w-auto rounded-lg border border-slate-200 bg-white object-contain"
          />
        </Pressable>
      ) : (
        <div className="flex items-center gap-1.5 text-xs text-slate-400 py-2">
          <Loader2 className="w-3.5 h-3.5 animate-spin" />
          加载原卷配图...
        </div>
      )}
      <Modal open={zoom} title="原卷题目配图高清预览" maxWidth="max-w-3xl" onClose={() => setZoom(false)}>
        {url && <img src={url} alt="原卷高清切图" className="w-full rounded-lg border border-slate-200" />}
      </Modal>
    </div>
  )
}

export function ManualCropModal({
  open,
  submissionId,
  questionId,
  questionNo,
  pageCount,
  initialPage = 1,
  initialBox,
  onClose,
  onSaved,
}: {
  open: boolean
  submissionId: number
  questionId: number
  questionNo: string
  pageCount: number
  initialPage?: number
  initialBox?: number[] | null
  onClose: () => void
  onSaved: () => void
}) {
  const [pageIdx, setPageIdx] = useState(Math.max(0, initialPage - 1))
  const [imgUrl, setImgUrl] = useState('')
  const [box, setBox] = useState<[number, number, number, number] | null>(
    initialBox && initialBox.length === 4
      ? [initialBox[0], initialBox[1], initialBox[2], initialBox[3]]
      : null,
  )
  const [dragStart, setDragStart] = useState<{ x: number; y: number } | null>(null)
  const [saving, setSaving] = useState(false)
  const [detecting, setDetecting] = useState(false)
  const [detectedBoxes, setDetectedBoxes] = useState<{ box: number[]; kind: string }[]>([])
  const [err, setErr] = useState('')
  const imgRef = useRef<HTMLImageElement | null>(null)

  const autoDetect = async () => {
    setDetecting(true)
    setErr('')
    try {
      const res = await action<{ regions: { box: number[]; kind: string }[] }>(
        `/submissions/${submissionId}/pages/${pageIdx + 1}/detect-figures`,
        undefined,
        'POST',
      )
      setDetectedBoxes(res.regions || [])
      if (res.regions?.length) {
        const b = res.regions[0].box
        setBox([b[0], b[1], b[2], b[3]])
      } else {
        setErr('未自动检测到明显图区，请直接用鼠标在下方拖拽框选。')
      }
    } catch (e) {
      setErr((e as Error).message)
    } finally {
      setDetecting(false)
    }
  }

  useEffect(() => {
    if (!open) return
    setPageIdx(Math.max(0, initialPage - 1))
    setBox(
      initialBox && initialBox.length === 4
        ? [initialBox[0], initialBox[1], initialBox[2], initialBox[3]]
        : null,
    )
    setErr('')
  }, [open, initialPage, initialBox])

  useEffect(() => {
    if (!open) return
    let active = true
    let objectUrl = ''
    authorized(`/api/v1/submissions/${submissionId}/pages/${pageIdx}`)
      .then((r) => r.blob())
      .then((b) => {
        if (active) {
          objectUrl = URL.createObjectURL(b)
          setImgUrl(objectUrl)
        }
      })
      .catch(() => {
        if (active) setErr('无法加载原卷页面')
      })
    return () => {
      active = false
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [open, submissionId, pageIdx])

  const getNormPoint = (e: React.MouseEvent) => {
    const el = imgRef.current
    if (!el) return null
    const rect = el.getBoundingClientRect()
    const x = Math.max(0, Math.min(1000, Math.round(((e.clientX - rect.left) / rect.width) * 1000)))
    const y = Math.max(0, Math.min(1000, Math.round(((e.clientY - rect.top) / rect.height) * 1000)))
    return { x, y }
  }

  const saveCrop = async () => {
    if (!box) return
    setSaving(true)
    setErr('')
    try {
      await action(`/questions/${questionId}/crop`, { page: pageIdx + 1, box }, 'PUT')
      onSaved()
      onClose()
    } catch (e) {
      setErr((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open={open}
      title={`框选第 ${questionNo} 题原卷配图`}
      subtitle="在下方原卷扫描图上按住鼠标左键拖拽框选题目与配图区域，松手后保存即可立即嵌入本题校对卡片。"
      maxWidth="max-w-3xl"
      onClose={onClose}
    >
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            {pageCount > 1 && (
              <>
                <span className="text-slate-500">原卷页码：</span>
                {Array.from({ length: pageCount }, (_, i) => (
                  <Pressable
                    key={i}
                    type="button"
                    onClick={() => {
                      setPageIdx(i)
                      setBox(null)
                      setDetectedBoxes([])
                    }}
                    className={`px-2.5 py-1 rounded border ${
                      pageIdx === i
                        ? 'bg-slate-900 text-white border-slate-900'
                        : 'bg-white text-slate-600 border-slate-200'
                    }`}
                  >
                    第 {i + 1} 页
                  </Pressable>
                ))}
              </>
            )}
            <Pressable
              type="button"
              disabled={detecting}
              onClick={autoDetect}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-teal-300 bg-teal-50 text-teal-800 font-medium hover:bg-teal-100 disabled:opacity-50"
            >
              {detecting ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <ScanSearch className="w-3.5 h-3.5" />
              )}
              自动识别本页配图框 (OpenCV)
            </Pressable>
          </div>
          {detectedBoxes.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-slate-500">候选图区：</span>
              {detectedBoxes.map((reg, idx) => (
                <Button
                  variant="secondary"
                  key={idx}
                  type="button"
                  onClick={() => setBox([reg.box[0], reg.box[1], reg.box[2], reg.box[3]])}
                >
                  {reg.kind === 'figure' ? `图区 ${idx + 1}` : `题块 ${idx + 1}`}
                </Button>
              ))}
            </div>
          )}
        </div>

        <div
          className="relative select-none border border-slate-200 rounded-xl overflow-hidden bg-slate-100 cursor-crosshair"
          onMouseDown={(e) => {
            const pt = getNormPoint(e)
            if (!pt) return
            setDragStart(pt)
            setBox([pt.x, pt.y, pt.x, pt.y])
          }}
          onMouseMove={(e) => {
            if (!dragStart) return
            const pt = getNormPoint(e)
            if (!pt) return
            setBox([
              Math.min(dragStart.x, pt.x),
              Math.min(dragStart.y, pt.y),
              Math.max(dragStart.x, pt.x),
              Math.max(dragStart.y, pt.y),
            ])
          }}
          onMouseUp={() => setDragStart(null)}
        >
          {imgUrl ? (
            <img ref={imgRef} src={imgUrl} alt="原卷框选页" draggable={false} className="w-full block" />
          ) : (
            <Skeleton rows={6} />
          )}
          {box && (
            <div
              className="absolute border-2 border-teal-600 bg-teal-500/15 pointer-events-none"
              style={{
                left: `${box[0] / 10}%`,
                top: `${box[1] / 10}%`,
                width: `${(box[2] - box[0]) / 10}%`,
                height: `${(box[3] - box[1]) / 10}%`,
              }}
            />
          )}
        </div>

        {err && (
          <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
            {err}
          </div>
        )}

        <div className="flex items-center justify-between gap-2">
          <span className="text-xs text-slate-500">
            {box ? `已框选区域：[${box.join(', ')}]` : '请在图片上拖拽框选题目或配图区域'}
          </span>
          <div className="flex items-center gap-2">
            <Button variant="secondary" type="button" onClick={onClose}>
              取消
            </Button>
            <Button
              variant="primary"
              type="button"
              disabled={saving || !box || box[2] - box[0] < 15 || box[3] - box[1] < 15}
              onClick={saveCrop}
            >
              {saving ? '保存中…' : '保存为本题原图'}
            </Button>
          </div>
        </div>
      </div>
    </Modal>
  )
}
