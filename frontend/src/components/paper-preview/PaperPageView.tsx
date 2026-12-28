import { useCallback, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { Props } from '../ExamPaperPreview'
import type { PaperItem, ReplaceMode } from '../../features/exam-studio/models'
import { face, paperSpec, type Layout, type SpacingMode } from '../../features/exam-studio/paperSpecs'
import { paginatePaper } from '../../features/exam-studio/paginatePaper'
import { PaperCover } from './PaperCover'
import { QuestionBlock, type SectionInfo } from './QuestionBlock'
import { QuestionTools, type Target } from './QuestionTools'
import { SlideStage } from './SlideStage'

type PageProps = Props & {
  sectionSummary: SectionInfo[]
  layout: Layout
  spacing: SpacingMode
  viewMode: 'student' | 'key'
  bookLabelOf: (item: PaperItem) => string
  onOpenCandidates?: (idx: number, mode: ReplaceMode, tier?: string) => void
  selectedIndex?: number
  onSelectQuestion?: (idx: number) => void
  initialPage?: number
  onPageChange?: (page: number) => void
  initialZoom?: 'page' | 'width' | number
  onZoomChange?: (zoom: 'page' | 'width' | number) => void
  showRail?: boolean
  onToggleRail?: () => void
}

export function PaperPageView(props: PageProps) {
  const {
    paper,
    layout,
    spacing,
    sectionSummary,
    viewMode,
    editable,
    selectedIndex,
    onSelectQuestion,
    initialPage,
    onPageChange,
    initialZoom,
    onZoomChange,
    showRail,
    onToggleRail,
  } = props
  const { width, height, columnWidth, bodyWidth, columnHeight, top, left, gap, wide, name } =
    paperSpec(layout)
  const student = viewMode === 'student'
  const [target, pick] = useState<Target>()
  const close = useCallback(() => pick(undefined), [])
  const ruler = useRef<HTMLDivElement>(null)
  const [sizes, measure] = useState<number[]>([])
  const [a3Density, setA3Density] = useState<0 | 1>(0)
  const effectiveDensity: 0 | 1 = wide ? a3Density : 0
  useLayoutEffect(() => {
    setA3Density(0)
  }, [paper.id, paper.revision, paper.items.length, layout, spacing, viewMode])
  const blocks = useMemo(
    () =>
      paper.items.map((item, i) => (
        <QuestionBlock
          key={i}
          idx={i}
          item={item}
          secInfo={sectionSummary.find((s) => s.start === i)}
          isStudentSheet={student}
          layout={layout}
          density={effectiveDensity}
          spacing={spacing}
        />
      )),
    [paper.items, sectionSummary, student, layout, effectiveDensity, spacing],
  )
  const cover = (
    <PaperCover
      paper={paper}
      sections={sectionSummary.length}
      isStudentSheet={student}
      compact={spacing === 'compact' || (wide && effectiveDensity >= 1)}
    />
  )
  useLayoutEffect(() => {
    let mounted = true
    const children = Array.from(ruler.current!.children)
    const update = () => {
      if (!mounted) return
      const next = children.map((el) => Math.ceil(el.getBoundingClientRect().height))
      measure((prev) => (next.length === prev.length && next.every((v, i) => v === prev[i]) ? prev : next))
    }
    const ro = new ResizeObserver(update)
    children.forEach((el) => ro.observe(el))
    update()
    void document.fonts.ready.then(update)
    return () => {
      mounted = false
      ro.disconnect()
    }
  }, [blocks, paper, effectiveDensity])
  const pages = useMemo(() => paginatePaper(layout, sizes[0] || 0, sizes.slice(1)), [layout, sizes])
  useLayoutEffect(() => {
    if (wide && sizes.length === paper.items.length + 1 && pages.length > 2 && a3Density < 1) {
      setA3Density(1)
    }
  }, [wide, sizes.length, paper.items.length, pages.length, a3Density])
  useLayoutEffect(close, [paper, close])

  return (
    <>
      <div
        className="stage-ruler physical-page"
        data-spacing={spacing}
        data-a3-density={wide ? effectiveDensity : undefined}
        aria-hidden="true"
        inert
        ref={ruler}
        style={{ width: columnWidth }}
      >
        <div style={{ width: wide ? columnWidth : bodyWidth }}>{cover}</div>
        {blocks}
      </div>
      <SlideStage
        layout={layout}
        count={pages.length}
        initialPage={initialPage}
        onPageChange={onPageChange}
        initialZoom={initialZoom}
        onZoomChange={onZoomChange}
        showRail={showRail}
        onToggleRail={onToggleRail}
        renderPage={(n, mini) => {
          const label = face(n, wide)
          return (
            <div
              className="physical-page stage-face"
              data-spacing={spacing}
              data-a3-density={wide ? effectiveDensity : undefined}
              style={{ width, height }}
            >
              {student && n % 2 === 0 && (
                <div className="stage-seal">
                  <span>姓名 ____________　　 班级 ____________　　 准考证号 ___________________</span>
                  <span>密　　封　　线　　内　　不　　要　　答　　题</span>
                </div>
              )}
              {wide && <div className="stage-fold" />}
              <div style={{ position: 'absolute', width: bodyWidth, height: columnHeight, top, left }}>
                {!wide && n === 0 && cover}
                <div style={{ display: 'flex', gap, alignItems: 'start' }}>
                  {pages[n].map((column, c) => (
                    <div key={c} style={{ width: columnWidth, flexShrink: 0 }}>
                      {wide && !n && !c && cover}
                      {column.map(({ index, scale }) => {
                        const active = !mini && (target?.idx === index || selectedIndex === index)
                        const canEdit = editable && !mini
                        return (
                          <div
                            key={index}
                            data-question={index + 1}
                            data-picked={active}
                            className="stage-item"
                            tabIndex={canEdit ? 0 : undefined}
                            onPointerMove={(e) => {
                              if (
                                canEdit &&
                                e.pointerType === 'mouse' &&
                                (e.movementX || e.movementY) &&
                                !target?.pinned &&
                                !active &&
                                matchMedia('(hover:hover) and (min-width: 769px)').matches
                              )
                                pick({ idx: index, el: e.currentTarget, pinned: false })
                            }}
                            onClick={(e) => {
                              onSelectQuestion?.(index)
                              if (canEdit) pick({ idx: index, el: e.currentTarget, pinned: true })
                            }}
                            onKeyDown={(e) => {
                              if (canEdit && e.key === 'Enter') {
                                onSelectQuestion?.(index)
                                pick({ idx: index, el: e.currentTarget, pinned: true })
                              }
                            }}
                            style={scale < 1 ? { height: columnHeight } : undefined}
                          >
                            {scale === 1 ? (
                              blocks[index]
                            ) : (
                              <div style={{ transformOrigin: 'top left', transform: 'scale(' + scale + ')' }}>
                                {blocks[index]}
                              </div>
                            )}
                          </div>
                        )
                      })}
                    </div>
                  ))}
                </div>
              </div>
              <div className="stage-footer">
                {wide && (
                  <>
                    <span>第 {label.sub_pages[0]} 版</span>
                    <span>第 {label.sub_pages[1]} 版</span>
                  </>
                )}
                <span>
                  {name} · {label.label}
                  {!wide && '（第 ' + (n + 1) + ' 页 / 共 ' + pages.length + ' 页）'}
                </span>
              </div>
            </div>
          )
        }}
      />
      {target && editable && (
        <QuestionTools
          {...props}
          target={target}
          close={close}
          pin={() => pick({ ...target, pinned: true })}
        />
      )}
    </>
  )
}
