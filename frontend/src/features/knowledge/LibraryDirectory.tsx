import { BookMarked, BookOpen, ChevronDown, ChevronRight, PanelLeftClose } from 'lucide-react'
import { Pressable, TierBadge } from '../../components/ui'
import type { LibraryModel } from './useKnowledgeLibrary'

export function LibraryDirectory({
  stage,
  rightTab,
  setRightTab,
  setSelectedId,
  collapsedBooks,
  collapsedChapters,
  filteredData,
  activeNode,
  textbookTree,
  toggleBook,
  toggleChapter,
  sm,
  onCollapse,
}: Pick<
  LibraryModel,
  | 'stage'
  | 'rightTab'
  | 'setRightTab'
  | 'setSelectedId'
  | 'collapsedBooks'
  | 'collapsedChapters'
  | 'filteredData'
  | 'activeNode'
  | 'textbookTree'
  | 'toggleBook'
  | 'toggleChapter'
  | 'sm'
> & { onCollapse?: () => void }) {
  return (
    <div className="lg:col-span-4 bg-white border border-[#d5dfe9] rounded-xl overflow-hidden">
      <div className="px-3.5 py-2.5 border-b border-slate-100 flex items-center justify-between gap-2 text-xs select-none">
        <span className="font-semibold text-slate-800 inline-flex items-center gap-1.5 min-w-0 truncate">
          <BookOpen className="w-4 h-4 text-teal-700 shrink-0" strokeWidth={1.8} />
          <span className="truncate">
            {stage === 'senior' ? '高中' : '初中'}
            {sm.label} · 教材目录
          </span>
          <span className="text-slate-400 tabular-nums shrink-0 font-normal">({filteredData.length})</span>
        </span>
        {onCollapse && (
          <button
            type="button"
            onClick={onCollapse}
            aria-label="收起教材目录栏"
            title="收起左侧教材目录栏，全宽阅读精讲卡"
            className="inline-flex items-center gap-1 h-6 px-2 rounded-md text-xs font-medium text-slate-500 hover:text-teal-900 hover:bg-teal-50 border border-transparent hover:border-teal-200 transition-colors shrink-0"
          >
            <PanelLeftClose className="w-4 h-4" strokeWidth={1.85} />
            <span>收起</span>
          </button>
        )}
      </div>
      <div className="max-h-[calc(100dvh-290px)] overflow-y-auto workbench-scroll divide-y divide-slate-100">
        {textbookTree.length === 0 && (
          <div className="p-8 text-center text-xs text-slate-400">当前筛选条件下无匹配知识点</div>
        )}
        {textbookTree.map((bookNode) => {
          const bookCollapsed = collapsedBooks.has(bookNode.key)
          return (
            <div key={bookNode.key} className="py-1.5">
              <button
                type="button"
                aria-expanded={!bookCollapsed}
                onClick={() => toggleBook(bookNode.key)}
                className="w-full px-3 py-2 flex items-center justify-between gap-2 text-left hover:bg-slate-50 rounded-lg"
              >
                <span className="flex items-center gap-1.5 min-w-0 text-xs font-bold text-slate-700">
                  {bookCollapsed ? (
                    <ChevronRight className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                  ) : (
                    <ChevronDown className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                  )}
                  <BookMarked size={15} className="text-teal-700 shrink-0" />
                  <span>{bookNode.title}</span>
                </span>
                <span className="text-[10.5px] text-slate-400 shrink-0 tabular-nums">
                  {bookNode.chapters.length} 章 · {bookNode.count} 点
                </span>
              </button>

              {!bookCollapsed && (
                <div className="px-2 pb-1 space-y-1">
                  {bookNode.chapters.map((chapter) => {
                    const chapterCollapsed = collapsedChapters.has(chapter.key)
                    return (
                      <div key={chapter.key} className="rounded-lg">
                        <button
                          type="button"
                          aria-expanded={!chapterCollapsed}
                          onClick={() => toggleChapter(chapter.key)}
                          className="w-full pl-3 pr-2.5 py-1.5 flex items-center justify-between gap-2 text-left hover:bg-slate-50 rounded-lg"
                        >
                          <span className="flex items-center gap-1 min-w-0 text-[11.5px] font-semibold text-slate-600">
                            {chapterCollapsed ? (
                              <ChevronRight className="w-3 h-3 text-slate-400 shrink-0" />
                            ) : (
                              <ChevronDown className="w-3 h-3 text-slate-400 shrink-0" />
                            )}
                            <span className="break-words">{chapter.name}</span>
                          </span>
                          <span className="text-[10px] text-slate-400 shrink-0">{chapter.count} 点</span>
                        </button>

                        {!chapterCollapsed && (
                          <div className="pl-4 pr-1 pb-1 space-y-1.5">
                            {chapter.sections.map((section) => (
                              <div key={section.key} className="space-y-1">
                                <div className="px-2 flex items-center justify-between gap-2 text-[10.5px] text-slate-400">
                                  <span className="break-words">{section.name}</span>
                                  <span className="shrink-0 tabular-nums">{section.nodes.length}</span>
                                </div>
                                {section.nodes.map((n) => {
                                  const isActive = activeNode?.id === n.id
                                  const freqPct = n.card ? Math.round(n.card.exam_frequency * 100) : null
                                  return (
                                    <Pressable
                                      key={n.id}
                                      type="button"
                                      onClick={() => {
                                        setSelectedId(n.id)
                                        if (rightTab === 'graph') setRightTab('card')
                                      }}
                                      className={`w-full text-left px-2.5 py-2 rounded-xl transition-colors border ${
                                        isActive
                                          ? 'bg-teal-50/90 border-teal-300/90 text-slate-900'
                                          : 'bg-white border-transparent hover:bg-slate-50 text-slate-700'
                                      }`}
                                    >
                                      <div className="flex items-center justify-between gap-2 text-[10.5px] text-slate-400">
                                        <span className="font-mono font-medium break-words">
                                          {n.code} · {n.module || n.chapter}
                                        </span>
                                        {freqPct !== null && (
                                          <span
                                            className={`shrink-0 tabular-nums font-semibold ${
                                              freqPct >= 85
                                                ? 'text-rose-600'
                                                : freqPct >= 75
                                                  ? 'text-sky-600'
                                                  : 'text-slate-400'
                                            }`}
                                          >
                                            考频 {freqPct}%
                                          </span>
                                        )}
                                      </div>
                                      <div className="text-[12.5px] font-semibold leading-snug mt-0.5 text-slate-900">
                                        {n.name}
                                      </div>
                                      <div className="flex flex-wrap items-center gap-1 mt-1">
                                        {n.tiers?.map((t) => (
                                          <TierBadge key={t} tier={t} />
                                        ))}
                                        {n.figure_svg && (
                                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-sky-50 text-sky-700 border border-sky-200/70">
                                            含配图
                                          </span>
                                        )}
                                        {n.matched_in?.slice(0, 2).map((m) => (
                                          <span
                                            key={m}
                                            className="text-[10px] px-1.5 py-0.5 rounded bg-teal-50 text-teal-700 border border-teal-200/70"
                                          >
                                            命中:{m}
                                          </span>
                                        ))}
                                      </div>
                                    </Pressable>
                                  )
                                })}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )
                  })}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
