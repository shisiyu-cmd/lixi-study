import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { ChevronLeft, ChevronRight, Minus, PanelLeftClose, PanelLeftOpen, Plus } from 'lucide-react'
import { face, paperSpec, type Layout } from '../../features/exam-studio/paperSpecs'
import './stage.css'

interface Props {
  layout: Layout
  count: number
  pages?: ReturnType<typeof face>[]
  initialPage?: number
  onPageChange?: (pageIndex: number) => void
  initialZoom?: 'page' | 'width' | number
  onZoomChange?: (zoom: 'page' | 'width' | number) => void
  showRail?: boolean
  onToggleRail?: () => void
  renderPage: (index: number, mini: boolean, active: boolean) => ReactNode
}

export function SlideStage({
  layout,
  count,
  pages,
  initialPage = 0,
  onPageChange,
  initialZoom = 'page',
  onZoomChange,
  showRail: controlledRail,
  onToggleRail,
  renderPage,
}: Props) {
  const { width, height, name, wide } = paperSpec(layout)
  const [current, select] = useState(initialPage)
  const [continuous, tile] = useState(false)
  const [internalRail, setInternalRail] = useState(true)
  const rail = controlledRail ?? internalRail
  const toggleRail = () => {
    if (onToggleRail) onToggleRail()
    else setInternalRail((v) => !v)
  }
  const [zoom, setZoomRaw] = useState<'page' | 'width' | number>(initialZoom)
  const setZoom = (next: 'page' | 'width' | number) => {
    setZoomRaw(next)
    onZoomChange?.(next)
  }
  const [size, resize] = useState({ w: 0, h: 0 })
  const [direction, turn] = useState(1)
  const desk = useRef<HTMLDivElement>(null)
  const strip = useRef<HTMLDivElement>(null)
  const active = Math.max(0, Math.min(current, count - 1))
  const labels = pages || Array.from({ length: count }, (_, i) => face(i, wide))
  const fit = (size.w - 32) / width
  const scale = Math.max(
    0.05,
    typeof zoom === 'number'
      ? zoom
      : zoom === 'width'
        ? Math.min(fit, 1.35)
        : Math.min(fit, (size.h - 24) / height, 1.15),
  )
  const adjust = (d: number) => setZoom(Math.max(0.45, Math.min(1.6, Math.round((scale + d) * 100) / 100)))

  useLayoutEffect(() => {
    const el = desk.current!
    const measure = () => resize({ w: el.clientWidth, h: el.clientHeight })
    const observer = new ResizeObserver(measure)
    measure()
    observer.observe(el)
    return () => observer.disconnect()
  }, [])
  useLayoutEffect(() => {
    select(active)
    const el = strip.current?.children[active] as HTMLElement | undefined
    const parent = strip.current
    if (!el || !parent) return
    if (
      el.offsetTop < parent.scrollTop ||
      el.offsetTop + el.offsetHeight > parent.scrollTop + parent.clientHeight
    )
      parent.scrollTop = el.offsetTop - (parent.clientHeight - el.offsetHeight) / 2
    if (
      el.offsetLeft < parent.scrollLeft ||
      el.offsetLeft + el.offsetWidth > parent.scrollLeft + parent.clientWidth
    )
      parent.scrollLeft = el.offsetLeft - (parent.clientWidth - el.offsetWidth) / 2
  }, [active, rail, layout, size])
  function position(i: number) {
    const el = desk.current!
    const sheet = el.children[i] as HTMLElement | undefined
    el.scrollTo({ top: continuous && sheet ? sheet.offsetTop - 12 : 0, left: 0 })
  }
  useLayoutEffect(() => {
    position(active)
  }, [continuous, zoom, count])
  function go(n: number) {
    const i = Math.max(0, Math.min(n, count - 1))
    turn(i > active ? 1 : -1)
    select(i)
    onPageChange?.(i)
    position(i)
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (
        e.defaultPrevented ||
        e.altKey ||
        e.ctrlKey ||
        e.metaKey ||
        e.shiftKey ||
        document.querySelector('dialog[open]') ||
        (e.target as HTMLElement)?.closest?.('input,select,textarea,[contenteditable=true],[role=combobox]')
      )
        return
      const rect = desk.current?.getBoundingClientRect()
      if (!rect || rect.bottom < 0 || rect.top > innerHeight) return
      const keys: Record<string, number> = {
        ArrowLeft: active - 1,
        PageUp: active - 1,
        ArrowRight: active + 1,
        PageDown: active + 1,
        Home: 0,
        End: count - 1,
      }
      if (Object.prototype.hasOwnProperty.call(keys, e.key)) {
        e.preventDefault()
        go(keys[e.key])
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  })
  function page(i: number, mini: boolean) {
    const ratio = mini ? Math.min(114 / width, 138 / height) : scale
    return (
      <div
        key={i}
        className="stage-sheet"
        data-page={i + 1}
        data-active={active === i}
        style={{ width: width * ratio, height: height * ratio }}
      >
        <div style={{ width, height, transform: 'scale(' + ratio + ')', transformOrigin: 'top left' }}>
          {renderPage(i, mini, i === active)}
        </div>
      </div>
    )
  }

  return (
    <div className="sheet-stage" data-rail={rail}>
      <div
        className="stage-strip no-print"
        aria-label="页面缩略图"
        aria-hidden={!rail || undefined}
        inert={!rail || undefined}
      >
        <div className="stage-strip-head">
          <span className="stage-strip-title">
            页面预览
            <small>{count}</small>
          </span>
          <button
            type="button"
            className="stage-strip-collapse"
            aria-label="收起页面预览栏"
            title="收起页面预览栏"
            onClick={toggleRail}
          >
            <PanelLeftClose size={15} />
          </button>
        </div>
        <div className="stage-strip-list" ref={strip}>
          {labels.map((label, i) => (
            <div key={i} className="stage-thumb">
              <button
                type="button"
                aria-current={i === active ? 'page' : undefined}
                aria-label={'转到' + label.label}
                onClick={() => go(i)}
              />
              <div aria-hidden="true" inert>
                {page(i, true)}
              </div>
              <span data-back={!!(i % 2)}>{label.label}</span>
              <small>{wide ? label.sub_pages.join('–') + ' 版' : 'P' + (i + 1)}</small>
            </div>
          ))}
        </div>
      </div>
      <div
        className="stage-desk"
        ref={desk}
        data-tiled={continuous}
        data-forward={direction > 0}
        onScroll={(e) => {
          if (!continuous) return
          const el = e.currentTarget
          const y = el.scrollTop + el.clientHeight / 2
          let index = 0
          for (const sheet of Array.from(el.children) as HTMLElement[]) {
            if (sheet.offsetTop > y) break
            index = Number(sheet.dataset.page) - 1
          }
          select(index)
        }}
      >
        {labels.map((_, i) => page(i, false))}
      </div>
      <div className="stage-dock no-print">
        <div>
          <button
            type="button"
            aria-label={rail ? '隐藏缩略图' : '显示缩略图'}
            title={rail ? '收起页面预览栏' : '展开页面预览栏'}
            aria-pressed={rail}
            onClick={toggleRail}
          >
            {rail ? <PanelLeftClose size={16} /> : <PanelLeftOpen size={16} />}
          </button>
          <button type="button" aria-label="上一面" disabled={!active} onClick={() => go(active - 1)}>
            <ChevronLeft size={16} />
            上一面
          </button>
          <div className="stage-page-info" aria-live="polite">
            <strong>{labels[active]?.label}</strong>
            <span>
              第 {active + 1} / {count} 面 · {pages ? '双面需' : '预计'} {Math.ceil(count / 2)} 张 {name}
            </span>
          </div>
          <button
            type="button"
            aria-label="下一面"
            disabled={active === count - 1}
            onClick={() => go(active + 1)}
          >
            下一面
            <ChevronRight size={16} />
          </button>
        </div>
        <div>
          <button type="button" aria-pressed={zoom === 'page'} onClick={() => setZoom('page')}>
            适合整页
          </button>
          <button type="button" aria-pressed={zoom === 'width'} onClick={() => setZoom('width')}>
            适合宽度
          </button>
          <button type="button" aria-label="缩小" disabled={scale <= 0.45} onClick={() => adjust(-0.1)}>
            <Minus size={14} />
          </button>
          <span>{Math.round(scale * 100)}%</span>
          <button type="button" aria-label="放大" disabled={scale >= 1.6} onClick={() => adjust(0.1)}>
            <Plus size={14} />
          </button>
          <button type="button" onClick={() => tile(!continuous)}>
            {continuous ? '单面翻页' : '连续平铺'}
          </button>
        </div>
      </div>
    </div>
  )
}
