import { Bot, Check, ChevronDown, Copy, RefreshCw, Settings2, X } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api } from '../lib/api'
import { Button, Modal, Select } from './ui'

type BridgeConfig = Awaited<ReturnType<typeof api.getAgentBridgeConfig>>
type BridgeJob = Awaited<ReturnType<typeof api.listAgentJobs>>[number]

const JOB_LABELS: Record<string, string> = {
  grade_submission: '拍卷识图批改',
  review_hints: '采分点核验',
  ai_variant: '情境变式',
  innovate_question: '校本创新题',
  distill_card: '教材精讲卡',
  step_check: '手写步骤核对',
}

export function GlobalAgentBar({ onOpenSettings }: { onOpenSettings: () => void }) {
  const [cfg, setCfg] = useState<BridgeConfig | null>(null)
  const [jobs, setJobs] = useState<BridgeJob[]>([])
  const [open, setOpen] = useState(false)
  const [switching, setSwitching] = useState(false)
  const [clearingAll, setClearingAll] = useState(false)
  const [copiedId, setCopiedId] = useState<number | null>(null)

  const loadState = useCallback(async () => {
    try {
      const [c, j] = await Promise.all([api.getAgentBridgeConfig(), api.listAgentJobs('all', 15)])
      setCfg(c)
      setJobs(j)
    } catch {
      // ignore unauthenticated or offline errors
    }
  }, [])

  useEffect(() => {
    void loadState()
    const onChanged = () => void loadState()
    window.addEventListener('lixi:agent-config-changed', onChanged)
    window.addEventListener('lixi:agent-job-created', onChanged)
    return () => {
      window.removeEventListener('lixi:agent-config-changed', onChanged)
      window.removeEventListener('lixi:agent-job-created', onChanged)
    }
  }, [loadState])

  const activeJobs = jobs.filter((j) => j.status === 'pending' || j.status === 'claimed')

  useEffect(() => {
    if (!activeJobs.length && !open) return
    const timer = window.setInterval(() => {
      void loadState()
    }, 3000)
    return () => window.clearInterval(timer)
  }, [activeJobs.length, open, loadState])

  if (!cfg) return null

  const stripParen = (name: string) => name.replace(/\s*[（(][^）)]*[）)]/g, '').trim()
  const shortAgent = stripParen(cfg.preferred_agent_name || 'Agent')
  const visShort = stripParen(cfg.vision_agent_name || shortAgent)
  const reaShort = stripParen(cfg.reasoning_agent_name || shortAgent)
  const hasSplit = Boolean(
    !cfg.ai_execution_mode.startsWith('api') &&
      (cfg.vision_agent || cfg.reasoning_agent) &&
      visShort !== reaShort,
  )
  const isApiFirst = cfg.ai_execution_mode === 'api_first'

  const handleCancelAllPending = async () => {
    if (!activeJobs.length) return
    setClearingAll(true)
    try {
      await Promise.all(activeJobs.map((j) => api.cancelAgentJob(j.id).catch(() => null)))
      await loadState()
      window.dispatchEvent(new CustomEvent('lixi:agent-config-changed'))
    } finally {
      setClearingAll(false)
    }
  }

  const handleQuickSwitch = async (nextAgent: string) => {
    setSwitching(true)
    try {
      await api.updateAgentBridgeConfig({
        ai_execution_mode: cfg.ai_execution_mode === 'api_first' ? 'agent_first' : cfg.ai_execution_mode,
        preferred_agent: nextAgent,
      })
      await loadState()
      window.dispatchEvent(new CustomEvent('lixi:agent-config-changed'))
    } finally {
      setSwitching(false)
    }
  }

  return (
    <>
      <button
        type="button"
        onClick={() => {
          setOpen(true)
          void loadState()
        }}
        title={
          hasSplit
            ? `已启用双路分流：识图走 ${cfg.vision_agent_name}，推理走 ${cfg.reasoning_agent_name}（点击查看任务队列）`
            : '查看或切换当前全局 AI Agent 与跨模块任务队列'
        }
        className={`inline-flex items-center gap-1.5 h-7 px-2.5 rounded-lg text-xs font-medium border transition-colors shrink-0 select-none ${
          activeJobs.length > 0
            ? 'bg-teal-700 text-white border-teal-800'
            : cfg.global_routing_active
              ? 'bg-teal-50 text-teal-900 border-teal-200 hover:bg-teal-100/80'
              : 'bg-white text-slate-700 border-[#cbd5e1] hover:border-teal-400'
        }`}
      >
        <Bot className="w-4 h-4 shrink-0" strokeWidth={1.8} />
        <span className={`hidden sm:inline truncate ${hasSplit ? 'max-w-[280px]' : 'max-w-[130px]'}`}>
          {isApiFirst ? 'API 优先' : hasSplit ? `识图 ${visShort} · 推理 ${reaShort}` : shortAgent}
        </span>
        {activeJobs.length > 0 && (
          <span className="inline-flex items-center justify-center min-w-4 h-4 px-1 rounded bg-white text-teal-800 text-[10px] font-bold tabular-nums">
            {activeJobs.length}
          </span>
        )}
        <ChevronDown className="w-3.5 h-3.5 opacity-60 shrink-0 hidden sm:block" strokeWidth={1.8} />
      </button>

      <Modal open={open} title="全局 AI Agent 路由与协作队列" width="max-w-xl" onClose={() => setOpen(false)}>
        <div className="space-y-4 text-xs">
          <div className="rounded-xl border border-teal-200 bg-teal-50/60 p-3.5 space-y-2.5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="flex-1 min-w-[240px]">
                <div className="font-bold text-slate-900">
                  当前全局通道：
                  {cfg.global_routing_active
                    ? hasSplit
                      ? `双路分流已接管（识图 ${visShort} · 推理 ${reaShort}）`
                      : `已接管 → ${cfg.preferred_agent_name}`
                    : isApiFirst
                      ? '传统 API 优先'
                      : `待启用（${cfg.preferred_agent_name}）`}
                </div>
                {hasSplit && (
                  <div className="flex flex-wrap gap-1.5 mt-1">
                    <span className="rounded-full bg-white border border-teal-200 px-2 py-0.5 text-[10px] font-semibold text-teal-800">
                      识图类 → {visShort}
                    </span>
                    <span className="rounded-full bg-white border border-indigo-200 px-2 py-0.5 text-[10px] font-semibold text-indigo-800">
                      推理类 → {reaShort}
                    </span>
                  </div>
                )}
                <div className="text-[11px] text-slate-600 mt-1 leading-relaxed">
                  在此切换 Agent 后，全站 7 项 AI 调用（拍卷、复核、出卷变式、创新题、知识蒸馏、步骤核对）统一生效
                </div>
              </div>
              <Button
                variant="glass"
                size="sm"
                type="button"
                className="shrink-0"
                onClick={() => {
                  setOpen(false)
                  onOpenSettings()
                }}
              >
                <Settings2 className="w-3.5 h-3.5" />
                完整设置与令牌
              </Button>
            </div>
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <label className="text-xs font-medium text-slate-700 shrink-0">快速切换默认 Agent：</label>
              <Select
                aria-label="全局快速切换 Agent"
                disabled={switching}
                value={cfg.preferred_agent}
                onChange={(e) => void handleQuickSwitch(e.target.value)}
                className="flex-1 min-w-[200px] text-xs"
              >
                {cfg.agent_catalog.map((ag) => (
                  <option key={ag.id} value={ag.id}>
                    {ag.name}
                  </option>
                ))}
                <option value="any">任意已接入 Agent</option>
              </Select>
              <Button
                variant="glass"
                size="sm"
                type="button"
                aria-label="刷新 Agent 状态"
                title="刷新状态"
                onClick={() => void loadState()}
              >
                <RefreshCw className="w-3.5 h-3.5" />
              </Button>
            </div>
          </div>

          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-slate-800">
                全站协作任务队列（待处理 {activeJobs.length} 条）
              </span>
              <div className="flex items-center gap-2">
                {activeJobs.length > 1 && (
                  <Button
                    variant="ghost"
                    size="sm"
                    type="button"
                    disabled={clearingAll}
                    onClick={() => void handleCancelAllPending()}
                  >
                    {clearingAll ? '清理中…' : '取消全部待处理'}
                  </Button>
                )}
                <span className="text-[11px] text-slate-500">外部 Agent 验算提交后各页面自动刷新</span>
              </div>
            </div>
            {jobs.length === 0 ? (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-center text-slate-500">
                暂无 Agent 任务。在任意页面触发拍卷解析、复核核验、情境变式、创新题或精讲卡蒸馏时都会在此汇总显示。
              </div>
            ) : (
              <div className="space-y-1.5 max-h-72 overflow-y-auto pr-1">
                {jobs.slice(0, 12).map((j) => (
                  <div
                    key={j.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2"
                  >
                    <div className="min-w-0 space-y-0.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono font-bold text-slate-800">#{j.id}</span>
                        <span className="font-medium text-teal-900">{JOB_LABELS[j.job_type] || j.job_type}</span>
                        <span className="text-slate-500">→ {j.target_agent_name}</span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                            j.status === 'completed'
                              ? 'bg-emerald-100 text-emerald-800'
                              : j.status === 'cancelled'
                                ? 'bg-slate-200 text-slate-600'
                                : 'bg-teal-100 text-teal-800'
                          }`}
                        >
                          {j.status === 'pending'
                            ? '待接单'
                            : j.status === 'claimed'
                              ? '处理中'
                              : j.status === 'completed'
                                ? '已回写'
                                : '已取消'}
                        </span>
                      </div>
                      {j.validation_error && (
                        <div className="text-[11px] text-rose-700">{j.validation_error}</div>
                      )}
                    </div>
                    {(j.status === 'pending' || j.status === 'claimed') && (
                      <div className="flex items-center gap-1">
                        <Button
                          variant="glass"
                          size="sm"
                          type="button"
                          onClick={() => {
                            void navigator.clipboard
                              ?.writeText(j.prompt)
                              .then(() => {
                                setCopiedId(j.id)
                                window.setTimeout(() => setCopiedId((c) => (c === j.id ? null : c)), 1600)
                              })
                              .catch(() => {})
                          }}
                        >
                          {copiedId === j.id ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                          {copiedId === j.id ? '已复制' : '复制指令'}
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          type="button"
                          aria-label={`取消任务 #${j.id}`}
                          onClick={async () => {
                            await api.cancelAgentJob(j.id)
                            await loadState()
                          }}
                        >
                          <X className="w-3 h-3" />
                        </Button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </Modal>
    </>
  )
}
