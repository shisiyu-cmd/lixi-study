import { useEffect, useRef, useState } from 'react'
import { authorized, request } from '../../lib/api'
import type { Paper } from '../../features/exam-studio/models'
import { face, paperPath, paperSpec, spacings, type Kind, type Layout, type SpacingMode } from '../../features/exam-studio/paperSpecs'
import { Button } from '../ui'
import { SlideStage } from './SlideStage'

type Meta = {
  revision: string
  page_count: number
  sheet_count: number
  pages: ReturnType<typeof face>[]
}

function ProofImage({
  url,
  label,
  retry,
  mini,
  active,
}: {
  url: string
  label: string
  retry: () => void
  mini: boolean
  active: boolean
}) {
  const ref = useRef<HTMLDivElement>(null)
  const [visible, show] = useState(false)
  const [src, setSrc] = useState('')
  const [error, fail] = useState('')
  useEffect(() => {
    if (visible) return
    if (active) {
      show(true)
      return
    }
    const io = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) show(true)
      },
      { rootMargin: '180px' },
    )
    io.observe(ref.current!)
    return () => io.disconnect()
  }, [visible, active])
  useEffect(() => {
    if (!visible) return
    const abort = new AbortController()
    let objectUrl = ''
    authorized(url, { signal: abort.signal })
      .then((res) => res.blob())
      .then((blob) => {
        if (abort.signal.aborted) return
        objectUrl = URL.createObjectURL(blob)
        setSrc(objectUrl)
      })
      .catch((e) => {
        if (!abort.signal.aborted) fail(e.message)
      })
    return () => {
      abort.abort()
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [url, visible])
  return (
    <div className="stage-proof" ref={ref}>
      {error ? (
        <div role="alert">
          {error} {!mini && <Button onClick={retry}>刷新预览</Button>}
        </div>
      ) : src ? (
        <img alt={label} src={src} onError={() => fail('页图加载失败')} />
      ) : (
        '正在加载页图…'
      )}
    </div>
  )
}

interface Props {
  paper: Paper
  kind: Kind
  layout: Layout
  spacing: SpacingMode
  onSheet: () => void
  onJumpToQuestion?: (index: number) => void
  busy: boolean
  initialPage?: number
  onPageChange?: (page: number) => void
  initialZoom?: 'page' | 'width' | number
  onZoomChange?: (zoom: 'page' | 'width' | number) => void
  showRail?: boolean
  onToggleRail?: () => void
}

export function ProofPageView({
  paper,
  layout,
  spacing,
  kind,
  onSheet,
  onJumpToQuestion,
  busy,
  initialPage,
  onPageChange,
  initialZoom,
  onZoomChange,
  showRail,
  onToggleRail,
}: Props) {
  const [result, loaded] = useState<{ paper: Paper; meta: Meta }>()
  const [error, fail] = useState('')
  const [attempt, refresh] = useState(0)
  const root = '/api/v1' + paperPath(paper)
  const query = '?kind=' + kind + '&layout=' + layout + '&spacing=' + spacing
  const spacingLabel = spacings.find((s) => s.value === spacing)?.label || '留白作答'
  const { name, dimensions, wide } = paperSpec(layout)
  const retry = () => refresh((n) => n + 1)
  useEffect(() => {
    const abort = new AbortController()
    loaded(undefined)
    fail('')
    request<Meta>(root + '/preview-meta' + query, { signal: abort.signal })
      .then((meta) => {
        if (!abort.signal.aborted) loaded({ paper, meta })
      })
      .catch((e) => {
        if (!abort.signal.aborted) fail(e.message)
      })
    return () => abort.abort()
  }, [root, query, paper, attempt])
  if (error) {
    const qMatch = error.match(/第\s*(\d+)\s*题/)
    const badQNo = qMatch ? Number(qMatch[1]) : null
    const canJump = Boolean(onJumpToQuestion && badQNo && badQNo >= 1 && badQNo <= paper.items.length)
    return (
      <div className="p-6 text-center space-y-3" role="alert">
        <div className="text-sm text-rose-800 bg-rose-50 border border-rose-200 rounded-xl px-4 py-3 inline-block max-w-2xl text-left">
          {error}
        </div>
        <div className="flex items-center justify-center gap-2">
          {canJump && badQNo != null && (
            <Button variant="primary" size="sm" onClick={() => onJumpToQuestion?.(badQNo - 1)}>
              定位到第 {badQNo} 题核对
            </Button>
          )}
          <Button variant="secondary" size="sm" onClick={retry}>
            重试
          </Button>
        </div>
      </div>
    )
  }
  if (!result || result.paper !== paper)
    return (
      <div className="stage-loading" role="status">
        正在排版并生成 PDF 真页…
      </div>
    )
  const { meta } = result
  return (
    <>
      <div className="stage-proof-label no-print">
        <span>
          {kind === 'sheet' ? '配套 ' + name + (wide ? ' 横版' : ' 竖版') + '答题卡' : 'PDF 印前真页'}（
          {dimensions} · {spacingLabel}） · 共 {meta.page_count} 面，双面打印需 {meta.sheet_count} 张 {name} 纸
          {kind === 'sheet' && ' · 与当前试卷尺寸一致'}
        </span>
        {kind === 'sheet' && (
          <Button size="sm" onClick={onSheet} disabled={busy}>
            下载当前规格答题卡 PDF
          </Button>
        )}
      </div>
      <SlideStage
        layout={layout}
        count={meta.page_count}
        pages={meta.pages}
        initialPage={initialPage}
        onPageChange={onPageChange}
        initialZoom={initialZoom}
        onZoomChange={onZoomChange}
        showRail={showRail}
        onToggleRail={onToggleRail}
        renderPage={(index, mini, active) => {
          const dpr = typeof window !== 'undefined' ? Math.min(2, Math.max(1, window.devicePixelRatio || 1)) : 1
          const pageScale = mini
            ? Number(Math.min(1.1, 0.65 * dpr).toFixed(2))
            : Number(Math.min(2.5, Math.max(1.85, 1.65 * dpr)).toFixed(2))
          const url =
            root +
            '/preview-pages/' +
            (index + 1) +
            '.png' +
            query +
            '&revision=' +
            meta.revision +
            '&scale=' +
            pageScale
          return (
            <ProofImage
              key={url}
              url={url}
              label={meta.pages[index].label}
              mini={mini}
              active={active}
              retry={retry}
            />
          )
        }}
      />
    </>
  )
}
