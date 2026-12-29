import {
  ArrowUpRight,
  Beaker,
  BookMarked,
  BookOpen,
  Bot,
  Check,
  Copy,
  Filter,
  GitBranch,
  Lightbulb,
  Loader2,
  PanelLeftOpen,
  Scale,
  Search,
  Sparkles,
  UploadCloud,
} from 'lucide-react'
import { useState } from 'react'
import { Subjects } from '../features/shared/Subjects'
import { type StageType, type SubjectType } from '../types'
import { KnowledgeGraphView } from './KnowledgeGraphView'
import { Button, Input, Modal, Pressable, SegmentedControl, Select, Textarea, TierBadge } from './ui'
import { useKnowledgeLibrary } from '../features/knowledge/useKnowledgeLibrary'
import { LibraryDirectory } from '../features/knowledge/LibraryDirectory'
import { KnowledgeCardPanel } from '../features/knowledge/KnowledgeCardPanel'
import { WorkedExamples } from '../features/knowledge/WorkedExamples'
import { ConfusionPanel } from '../features/knowledge/ConfusionPanel'
import { ExperimentsPanel } from '../features/knowledge/ExperimentsPanel'
import { VariantPanel } from '../features/knowledge/VariantPanel'

export function KnowledgeLibrary({
  onPracticeNode,
  admin = true,
}: {
  onPracticeNode?: (nodeId: number, subject: SubjectType, stage: StageType) => void
  admin?: boolean
}) {
  const [copiedDistill, setCopiedDistill] = useState(false)
  const [dirFolded, setDirFolded] = useState<boolean>(() => {
    try {
      return localStorage.getItem('lixi_kb_dir_collapsed') === '1'
    } catch {
      return false
    }
  })
  const toggleDir = (next: boolean) => {
    setDirFolded(next)
    try {
      localStorage.setItem('lixi_kb_dir_collapsed', next ? '1' : '0')
    } catch {
      // ignore
    }
  }
  const model = useKnowledgeLibrary()
  const {
    data,
    error,
    stage,
    setStage,
    sub,
    setSub,
    q,
    setQ,
    book,
    setBook,
    moduleFilter,
    setModuleFilter,
    onlyTiered,
    setOnlyTiered,
    sortBy,
    setSortBy,
    rightTab,
    setRightTab,
    setSelectedId,
    distillOpen,
    setDistillOpen,
    tbBook,
    setTbBook,
    secTitle,
    setSecTitle,
    rawText,
    setRawText,
    distillBusy,
    distillMsg,
    pendingDistillJob,
    setPendingDistillJob,
    allModules,
    activeNode,
    activeCard,
    distilledCount,
    tieredCount,
    openDistillForActive,
    submitDistill,
  } = model
  return (
    <div className="space-y-4">
      {pendingDistillJob && (
        <div role="status" className="rounded-2xl border border-teal-200 bg-teal-50/90 px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs text-teal-950">
          <div className="flex items-center gap-2">
            <Bot className="w-4 h-4 text-teal-700 shrink-0" />
            <span>
              教材精讲卡蒸馏任务 #{pendingDistillJob.id} 已派发给全局 Agent「{pendingDistillJob.target_agent_name}」（免 API Key），提炼回写后将自动刷新卡片。
            </span>
          </div>
          <div className="flex items-center gap-1.5">
            <Button
              variant="glass"
              size="sm"
              type="button"
              onClick={() => {
                void navigator.clipboard
                  ?.writeText(pendingDistillJob.prompt)
                  .then(() => {
                    setCopiedDistill(true)
                    window.setTimeout(() => setCopiedDistill(false), 1600)
                  })
                  .catch(() => {})
              }}
            >
              {copiedDistill ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
              {copiedDistill ? '已复制指令' : '复制任务指令'}
            </Button>
            <Button variant="ghost" size="sm" type="button" onClick={() => setPendingDistillJob(null)}>
              隐藏
            </Button>
          </div>
        </div>
      )}
      {/* Unified Editorial Command Bar */}
      <div className="bg-white border border-slate-200/90 rounded-2xl p-4 sm:p-5 shadow-2xs space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-teal-50 border border-teal-200/80 text-teal-700 flex items-center justify-center shrink-0">
              <BookMarked className="w-4.5 h-4.5" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-base font-bold text-slate-900 tracking-tight">人教版教材蒸馏知识库</h2>
                <span className="text-[11px] px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200/80 font-semibold tabular-nums">
                  精讲卡 {distilledCount}/{data?.length || 0}
                </span>
                <span className="text-[11px] px-2 py-0.5 rounded-full bg-sky-50 text-sky-800 border border-sky-200/80 font-semibold tabular-nums">
                  含中高考多步母题 {tieredCount} 项
                </span>
              </div>
              <p className="text-xs text-slate-500 mt-0.5">
                四科独立索引 · 混合语义向量 + BM25F 检索 · 严格按人教版册别防超纲截断
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              type="button"
              disabled={!activeNode || !admin}
              title={admin ? '从教材原文原创提炼精讲知识卡' : '仅空间管理员可蒸馏导入共享教材知识卡'}
              onClick={openDistillForActive}
            >
              <UploadCloud className="w-3.5 h-3.5" />
              蒸馏导入新章节
            </Button>
          </div>
        </div>

        {/* Row 2: Subject + Stage + Search + Progress */}
        <div className="flex flex-wrap items-center gap-2.5 pt-1">
          <Subjects value={sub} change={setSub} />

          <SegmentedControl<StageType>
            label="学段切换"
            value={stage}
            change={setStage}
            options={[
              { value: 'senior', label: '高中（人教新教材）' },
              { value: 'junior', label: '初中（2024新人教）' },
            ]}
          />

          <Select
            aria-label="教材进度"
            value={book}
            onChange={(e) => setBook(+e.target.value)}
            className="text-xs text-slate-700"
          >
            {[1, 2, 3, 4, 5, 6].map((i) => (
              <option key={i} value={i}>
                {i === 6 ? '全部册别' : `仅前 ${i} 册（防超纲）`}
              </option>
            ))}
          </Select>

          <div className="relative flex-1 min-w-[220px]">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <Input
              aria-label="搜索知识点"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="搜公式、模型、易错点或直接贴题干描述（支持语义检索）..."
              className="w-full pl-8 pr-3 text-xs bg-slate-50/70"
            />
          </div>
        </div>

        {/* Row 3: Module Chips + Quick Filters */}
        {allModules.length > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] text-slate-400 inline-flex items-center gap-1 mr-1">
                <Filter className="w-3 h-3" /> 模块：
              </span>
              <Button
                type="button"
                size="sm"
                variant={moduleFilter === '' ? 'primary' : 'glass'}
                onClick={() => setModuleFilter('')}
              >
                全部 ({data?.length || 0})
              </Button>
              {allModules.map((mod) => (
                <Button
                  key={mod}
                  type="button"
                  size="sm"
                  variant={moduleFilter === mod ? 'primary' : 'glass'}
                  onClick={() => setModuleFilter(moduleFilter === mod ? '' : mod)}
                >
                  {mod}
                </Button>
              ))}
            </div>

            <div className="flex items-center gap-3 text-xs text-slate-600">
              <label className="inline-flex items-center gap-1.5 cursor-pointer select-none">
                <Input
                  type="checkbox"
                  checked={onlyTiered}
                  onChange={(e) => setOnlyTiered(e.target.checked)}
                  className="accent-teal-700"
                />
                仅看含中档/压轴母题
              </label>
              <Select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as 'book' | 'freq')}
                className="text-xs text-slate-700"
              >
                <option value="book">按教材册别排序</option>
                <option value="freq">按中高考考频排序</option>
              </Select>
            </div>
          </div>
        )}
      </div>

      {error && (
        <div role="alert" className="bg-rose-50 border border-rose-200 rounded-xl p-3 text-xs text-rose-700">
          {error}
        </div>
      )}

      {/* Split Master-Detail Workspace */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {!dirFolded && <LibraryDirectory {...model} onCollapse={() => toggleDir(true)} />}
        {/* Right Editorial Detail Workspace */}
        <div className={`${dirFolded ? 'lg:col-span-12' : 'lg:col-span-8'} space-y-3`}>
          {dirFolded && (
            <div className="no-print flex items-center justify-between gap-2 rounded-lg border border-[#d5dfe9] bg-white px-3 py-1.5 text-xs select-none">
              <Button
                variant="glass"
                size="sm"
                type="button"
                aria-label="展开教材目录栏"
                title="展开左侧四级教材目录"
                onClick={() => toggleDir(false)}
              >
                <PanelLeftOpen className="w-4 h-4 text-teal-700" strokeWidth={1.85} />
                <span>展开教材目录</span>
              </Button>
              {activeNode && (
                <span className="text-slate-500 truncate">
                  当前：{activeNode.code} · {activeNode.name}
                </span>
              )}
            </div>
          )}
          {!activeNode ? (
            <div className="bg-white border border-slate-200 rounded-2xl p-12 text-center text-sm text-slate-400">
              从左侧选择一个知识点，查看人教版蒸馏精讲卡、配套矢量图、先修关系与真题变式。
            </div>
          ) : (
            <div className="bg-white border border-slate-200/90 rounded-2xl overflow-hidden shadow-2xs">
              {/* Node Header + Clean Mode Tabs */}
              <div className="px-5 pt-5 pb-4 border-b border-slate-100 space-y-3.5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono text-[11px] px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-semibold">
                        {activeNode.code}
                      </span>
                      <span className="text-[11px] px-2 py-0.5 rounded bg-teal-50 text-teal-800 border border-teal-200/70 font-medium">
                        {activeNode.book_title ||
                          activeNode.card?.textbook_book ||
                          `第 ${activeNode.book} 册`}
                      </span>
                      {activeNode.module && (
                        <span className="text-[11px] px-2 py-0.5 rounded bg-slate-50 text-slate-600 border border-slate-200/70">
                          {activeNode.module}
                        </span>
                      )}
                      {activeNode.tiers?.map((t) => (
                        <TierBadge key={t} tier={t} />
                      ))}
                    </div>
                    <h3 className="text-lg font-bold text-slate-900 tracking-tight">{activeNode.name}</h3>
                    <div className="text-xs text-slate-500 flex flex-wrap items-center gap-3">
                      <span>{activeCard?.section_title || activeNode.chapter}</span>
                      {activeCard && (
                        <span className="text-sky-700 font-semibold tabular-nums">
                          中高考考频指数 {Math.round(activeCard.exam_frequency * 100)}%
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {onPracticeNode && (
                      <Button
                        variant="primary"
                        size="sm"
                        type="button"
                        onClick={() => onPracticeNode(activeNode.id, sub, stage)}
                      >
                        用此点去出卷
                        <ArrowUpRight className="w-3.5 h-3.5" />
                      </Button>
                    )}
                    <Button
                      variant="secondary"
                      size="sm"
                      type="button"
                      disabled={!admin}
                      title={admin ? '编辑或重新蒸馏该考点的教材精讲卡' : '仅空间管理员可编辑/重蒸馏共享教材知识卡'}
                      onClick={openDistillForActive}
                    >
                      编辑/重蒸馏
                    </Button>
                  </div>
                </div>

                {/* Clean Workspace Tabs */}
                <div className="inline-flex flex-wrap bg-slate-100 p-0.5 rounded-lg text-xs gap-0.5">
                  {(
                    [
                      ['card', '精讲卡与配图', BookOpen],
                      [
                        'examples',
                        `经典例题${activeCard?.worked_examples?.length ? ` ${activeCard.worked_examples.length}` : ''}`,
                        Lightbulb,
                      ],
                      ['confusion', '易混辨析', Scale],
                      ['experiments', '实验专题', Beaker],
                      ['variant', '变式工坊', Sparkles],
                      ['graph', '先修图谱', GitBranch],
                    ] as const
                  ).map(([id, label, Icon]) => (
                    <Pressable
                      key={id}
                      type="button"
                      onClick={() => setRightTab(id)}
                      className={`inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-md font-semibold transition-all ${
                        rightTab === id
                          ? 'bg-white text-teal-800 shadow-xs'
                          : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      <Icon className="w-3.5 h-3.5" />
                      {label}
                    </Pressable>
                  ))}
                </div>
              </div>

              {rightTab === 'card' && <KnowledgeCardPanel {...model} activeNode={activeNode} />}
              {rightTab === 'examples' && <WorkedExamples key={activeNode.id} {...model} activeNode={activeNode} />}
              {rightTab === 'confusion' && <ConfusionPanel {...model} activeNode={activeNode} />}
              {rightTab === 'experiments' && <ExperimentsPanel {...model} activeNode={activeNode} />}
              {rightTab === 'variant' && <VariantPanel {...model} />}
              {/* TAB 3: Full Subject Prerequisite DAG Graph */}
              {rightTab === 'graph' && (
                <div className="p-4">
                  <KnowledgeGraphView
                    stage={stage}
                    subject={sub}
                    onOpenNode={(nodeId) => {
                      setModuleFilter('')
                      setOnlyTiered(false)
                      setQ('')
                      setSelectedId(nodeId)
                      setRightTab('card')
                    }}
                    onExportExam={(nodeId) => onPracticeNode?.(nodeId, sub, stage)}
                  />
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Distillation Modal */}
      <Modal
        open={distillOpen}
        onClose={() => setDistillOpen(false)}
        title="教材章节在线蒸馏"
        subtitle={activeNode ? `目标知识点：[${activeNode.code}] ${activeNode.name}` : undefined}
        width="max-w-xl"
      >
        <form onSubmit={submitDistill} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">人教版教材册别</label>
              <Input
                required
                value={tbBook}
                onChange={(e) => setTbBook(e.target.value)}
                className="w-full text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">章节标题</label>
              <Input
                required
                value={secTitle}
                onChange={(e) => setSecTitle(e.target.value)}
                className="w-full text-xs"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              粘贴教材原节要点 / 教研笔记（自动转述重组，合规去版权）
            </label>
            <Textarea
              required
              rows={6}
              value={rawText}
              onChange={(e) => setRawText(e.target.value)}
              placeholder="粘贴人教版教材对应小节的定义、定理推导、典型例题思路与易错提醒..."
              className="w-full text-xs"
            />
          </div>
          {distillMsg && <div className="text-xs text-rose-700">{distillMsg}</div>}
          <div className="flex justify-end gap-2 pt-1">
            <Button variant="secondary" size="sm" type="button" onClick={() => setDistillOpen(false)}>
              取消
            </Button>
            <Button
              variant="primary"
              size="sm"
              type="submit"
              disabled={distillBusy || rawText.trim().length < 10}
            >
              {distillBusy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              {distillBusy ? '正在蒸馏入库...' : '生成精讲卡并入库'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
