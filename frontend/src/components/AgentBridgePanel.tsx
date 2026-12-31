import {
  Activity,
  AlertTriangle,
  ArrowLeftRight,
  Bot,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  FileText,
  KeyRound,
  Play,
  RefreshCw,
  Shield,
  Sparkles,
  Square,
  Terminal,
  Trash2,
  XCircle,
} from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../lib/api'
import { streamSSE } from '../lib/sse'
import { SUBJECT_META, type SubjectType } from '../types'
import { Button, Card, Input, Pressable, Select, Switch } from './ui'

const ALL_SUBJECTS: SubjectType[] = ['math', 'physics', 'chemistry', 'biology']

export type ExecutionMode = 'agent_first' | 'agent_only' | 'api_first'

type BridgeConfig = Awaited<ReturnType<typeof api.getAgentBridgeConfig>>
type BridgeJob = Awaited<ReturnType<typeof api.listAgentJobs>>[number]
type SystemLogsResponse = Awaited<ReturnType<typeof api.getSystemLogs>>
type SelfCheckReport = Awaited<ReturnType<typeof api.runSystemSelfCheck>>
type ManagedWorkerStatus = Awaited<ReturnType<typeof api.getManagedWorkerStatus>>

const LOG_LEVEL_OPTIONS: { value: 'DEBUG' | 'INFO' | 'WARNING' | 'ERROR'; label: string }[] = [
  { value: 'INFO', label: 'INFO 及以上（全流程）' },
  { value: 'WARNING', label: 'WARNING 及以上（告警与错误）' },
  { value: 'ERROR', label: '仅 ERROR（报错）' },
  { value: 'DEBUG', label: 'DEBUG 及以上（含调试）' },
]

const LOG_CATEGORY_OPTIONS: { value: string; label: string }[] = [
  { value: 'all', label: '全部分类' },
  { value: 'mcp', label: 'MCP 双向工具' },
  { value: 'agent_bridge', label: 'Agent 桥接任务' },
  { value: 'grading', label: '拍卷与判分' },
  { value: 'omr', label: 'OMR 读卡' },
  { value: 'paper', label: '组卷与草稿' },
  { value: 'self_check', label: '系统自检' },
  { value: 'updater', label: '桌面流式更新' },
  { value: 'auth', label: '登录与权限' },
  { value: 'desktop', label: '桌面服务' },
  { value: 'http', label: 'HTTP 接口' },
  { value: 'system', label: '系统事件' },
]

const MODE_OPTIONS: { value: ExecutionMode; label: string }[] = [
  { value: 'agent_first', label: 'Agent 优先（推荐）' },
  { value: 'agent_only', label: '仅用 Agent（0 API）' },
  { value: 'api_first', label: 'API 优先（传统直连）' },
]

const MODE_DESCRIPTIONS: Record<ExecutionMode, string> = {
  agent_first:
    '默认优先由下方所选 Agent 承接 AI 变式、拍卷批改与知识提炼，完整保留本地工作台；无需配置第三方 API Key，如已填写下方 API 也可按需兜底。',
  agent_only:
    '纯 Agent 模式：不调用任何云端模型 API Key，所有 AI 协作统一通过你授权的外部 Agent 接入并在本地完成验算与复核。',
  api_first:
    '优先沿用下方传统 API Key 模型直连；你仍可随时签发 Agent 令牌在外部 Agent 中连接工作台。',
}

export function AgentBridgePanel({
  onModeChange,
  section = 'all',
}: {
  onModeChange?: (mode: ExecutionMode, preferredAgentName: string) => void
  section?: 'all' | 'agent' | 'diagnostics'
}) {
  const showAgent = section === 'all' || section === 'agent'
  const showDiagnostics = section === 'all' || section === 'diagnostics'
  const [config, setConfig] = useState<BridgeConfig | null>(null)
  const [jobs, setJobs] = useState<BridgeJob[]>([])
  const [loading, setLoading] = useState(true)
  const [savingMode, setSavingMode] = useState(false)
  const [statusMsg, setStatusMsg] = useState<{ ok: boolean; text: string } | null>(null)

  // Token issuer form state
  const [tokenAgentKind, setTokenAgentKind] = useState('antigravity')
  const [tokenLabel, setTokenLabel] = useState('')
  const [tokenSubjects, setTokenSubjects] = useState<SubjectType[]>([...ALL_SUBJECTS])
  const [tokenCanWrite, setTokenCanWrite] = useState(true)
  const [issuing, setIssuing] = useState(false)
  const [freshToken, setFreshToken] = useState<{ token: string; agent_kind: string; notice: string } | null>(null)

  // Snippet tab & copy feedback
  const [snippetTab, setSnippetTab] = useState('antigravity')
  const [copiedKey, setCopiedKey] = useState('')

  // Runtime diagnostics logs & non-destructive self-check
  const [logsData, setLogsData] = useState<SystemLogsResponse | null>(null)
  const [logsLoading, setLogsLoading] = useState(false)
  const [logLevel, setLogLevel] = useState<'DEBUG' | 'INFO' | 'WARNING' | 'ERROR'>('INFO')
  const [logCategory, setLogCategory] = useState('all')
  const [logQuery, setLogQuery] = useState('')
  const [expandedLogIds, setExpandedLogIds] = useState<Record<number, boolean>>({})
  const [selfCheck, setSelfCheck] = useState<SelfCheckReport | null>(null)
  const [checkingSelf, setCheckingSelf] = useState(false)
  const [liveStreamEnabled, setLiveStreamEnabled] = useState(true)
  const [logStreamConnected, setLogStreamConnected] = useState(false)
  const [jobStreamConnected, setJobStreamConnected] = useState(false)
  const logQueryCommittedRef = useRef('')
  const [committedLogQuery, setCommittedLogQuery] = useState('')

  // Managed local/desktop resident Worker state
  const [workerStatus, setWorkerStatus] = useState<ManagedWorkerStatus | null>(null)
  const [workerRunner, setWorkerRunner] = useState<'codex' | 'gemini' | 'claude' | 'exec'>('codex')
  const [workerExecCmd, setWorkerExecCmd] = useState('')
  const [workerBusy, setWorkerBusy] = useState(false)
  const [workerLogsOpen, setWorkerLogsOpen] = useState(false)

  const loadWorkerStatus = async () => {
    try {
      const ws = await api.getManagedWorkerStatus()
      setWorkerStatus(ws)
      if (ws.running && ws.runner && ['codex', 'gemini', 'claude', 'exec'].includes(ws.runner)) {
        setWorkerRunner(ws.runner as 'codex' | 'gemini' | 'claude' | 'exec')
      } else if (!ws.running) {
        setWorkerRunner((prev) => {
          if (prev === 'exec') return prev
          if (ws.detected_clis[prev]) return prev
          if (ws.detected_clis.codex) return 'codex'
          if (ws.detected_clis.gemini) return 'gemini'
          if (ws.detected_clis.claude) return 'claude'
          return prev
        })
      }
    } catch {
      // ignore if unavailable
    }
  }

  const handleStartWorker = async () => {
    setWorkerBusy(true)
    setStatusMsg(null)
    try {
      const ws = await api.startManagedWorker({
        runner: workerRunner,
        exec_cmd: workerRunner === 'exec' ? workerExecCmd.trim() : '',
        subjects: tokenSubjects.length > 0 ? tokenSubjects : [...ALL_SUBJECTS],
        interval: 3,
        max_retries: 3,
      })
      setWorkerStatus(ws)
      setWorkerLogsOpen(true)
      await loadAll(true)
      setStatusMsg({
        ok: true,
        text:
          ws.matches_vision_route === false && ws.route_mismatch_hint
            ? `桌面常驻 Worker 已连接（处理器：${ws.runner}，PID ${ws.pid ?? '-'}），但${ws.route_mismatch_hint}`
            : `桌面常驻 Worker 已连接并匹配当前识图路由（处理器：${ws.runner}，PID ${ws.pid ?? '-'}），将自动接单并按校验门禁回写待复核。`,
      })
    } catch (err) {
      setStatusMsg({ ok: false, text: err instanceof Error ? err.message : '启动桌面托管 Worker 失败' })
    } finally {
      setWorkerBusy(false)
    }
  }

  const handleStopWorker = async () => {
    setWorkerBusy(true)
    setStatusMsg(null)
    try {
      const ws = await api.stopManagedWorker()
      setWorkerStatus(ws)
      await loadAll(true)
      setStatusMsg({ ok: true, text: '已停止桌面托管 Worker 并自动吊销其临时托管令牌。' })
    } catch (err) {
      setStatusMsg({ ok: false, text: err instanceof Error ? err.message : '停止桌面托管 Worker 失败' })
    } finally {
      setWorkerBusy(false)
    }
  }

  const loadLogs = async (
    opts?: {
      level?: 'DEBUG' | 'INFO' | 'WARNING' | 'ERROR'
      category?: string
      q?: string
    },
    silent = false,
  ) => {
    if (!silent) setLogsLoading(true)
    try {
      const res = await api.getSystemLogs({
        level: opts?.level ?? logLevel,
        category: opts?.category ?? logCategory,
        q: opts?.q ?? logQuery,
        limit: 80,
      })
      setLogsData(res)
    } catch {
      // Keep existing logs snapshot if background refresh fails
    } finally {
      if (!silent) setLogsLoading(false)
    }
  }

  const handleRunSelfCheck = async () => {
    setCheckingSelf(true)
    setStatusMsg(null)
    try {
      const report = await api.runSystemSelfCheck(true)
      setSelfCheck(report)
      await loadLogs(undefined, true)
      setStatusMsg({
        ok: report.ok,
        text: report.ok
          ? `系统自检通过（${report.summary.passed}/${report.summary.total} 通过，告警 ${report.summary.warned}，耗时 ${report.duration_ms} ms）`
          : `系统自检发现 ${report.summary.failed} 项异常，请展开下方自检详情与运行日志查看。`,
      })
    } catch (err) {
      setStatusMsg({ ok: false, text: err instanceof Error ? err.message : '运行系统自检失败' })
    } finally {
      setCheckingSelf(false)
    }
  }

  const handleClearLogs = async () => {
    try {
      const res = await api.clearSystemLogs()
      await loadLogs(undefined, true)
      setStatusMsg({ ok: true, text: `已清空面板内存日志 ${res.removed} 条（磁盘脱敏轮转日志保留用于溯源）。` })
    } catch (err) {
      setStatusMsg({ ok: false, text: err instanceof Error ? err.message : '清空日志失败' })
    }
  }

  const handleCopyDiagSummary = async () => {
    const lines: string[] = [
      `# 理析学情运行诊断摘要 (${new Date().toLocaleString('zh-CN')})`,
      `- AI 执行模式：${config?.ai_execution_mode || '-'} · 首选 Agent：${config?.preferred_agent_name || '-'}`,
      `- 双向 MCP 工具数：${config?.mcp_tool_count ?? 24}`,
      `- 运行日志统计：错误 ${logsData?.error_count ?? 0} 条 · 告警 ${logsData?.warning_count ?? 0} 条`,
      `- 本地日志文件：${logsData?.log_file || '-'}`,
    ]
    if (selfCheck) {
      lines.push(
        '',
        `## 一键自检结果 (${selfCheck.ok ? 'PASS' : 'FAIL'}, ${selfCheck.duration_ms} ms)`,
        ...selfCheck.checks.map((c) => `- [${c.status.toUpperCase()}] ${c.label}: ${c.detail} (${c.duration_ms} ms)`),
      )
    }
    const recent = (logsData?.items || []).slice(0, 20)
    if (recent.length > 0) {
      lines.push(
        '',
        '## 最近运行日志（已自动脱敏）',
        ...recent.map(
          (r) =>
            `- [${r.ts}] [${r.level}] [${r.category}] ${r.event}: ${r.message}` +
            (r.status_code ? ` (HTTP ${r.status_code})` : '') +
            (r.request_id ? ` [req:${r.request_id}]` : '') +
            (r.detail ? `\n  detail: ${r.detail.replace(/\n/g, ' | ').slice(0, 300)}` : ''),
        ),
      )
    }
    await copyText('diag-summary', lines.join('\n'))
  }

  const loadAll = async (silent = false) => {
    if (!silent) setLoading(true)
    try {
      const [cfg, jobList] = await Promise.all([
        api.getAgentBridgeConfig(),
        showAgent ? api.listAgentJobs('all', 12) : Promise.resolve([]),
      ])
      setConfig(cfg)
      if (showAgent) setJobs(jobList)
      const pref = cfg.preferred_agent || 'antigravity'
      setTokenAgentKind((prev) => (prev ? prev : pref === 'any' ? 'antigravity' : pref))
      if (cfg.setup_snippets[pref]) setSnippetTab(pref)
      onModeChange?.(cfg.ai_execution_mode, cfg.preferred_agent_name)
      if (showDiagnostics) void loadLogs(undefined, true)
      if (showAgent) void loadWorkerStatus()
    } catch (err) {
      setStatusMsg({ ok: false, text: err instanceof Error ? err.message : '加载 Agent 接入配置失败' })
    } finally {
      if (!silent) setLoading(false)
    }
  }

  useEffect(() => {
    void loadAll()
  }, [section])

  // Refresh managed desktop worker logs & counters while running
  useEffect(() => {
    if (!showAgent || !workerStatus?.running) return
    const timer = window.setInterval(() => {
      void loadWorkerStatus()
    }, 3500)
    return () => window.clearInterval(timer)
  }, [showAgent, workerStatus?.running])

  // Real-time SSE stream for runtime diagnostics logs (auto-reconnects when filters change)
  useEffect(() => {
    if (!showDiagnostics || !liveStreamEnabled) {
      setLogStreamConnected(false)
      return
    }
    const ctrl = new AbortController()
    let alive = true
    const qs = new URLSearchParams()
    qs.set('level', logLevel)
    if (logCategory && logCategory !== 'all') qs.set('category', logCategory)
    if (committedLogQuery.trim()) qs.set('q', committedLogQuery.trim())
    qs.set('limit', '80')

    void streamSSE(`/api/v1/system/logs/stream?${qs.toString()}`, {
      signal: ctrl.signal,
      onOpen: () => {
        if (alive) setLogStreamConnected(true)
      },
      onEvent: (eventName, data) => {
        if (!alive || !data || typeof data !== 'object') return
        if (eventName === 'snapshot') {
          setLogsData(data as SystemLogsResponse)
        } else if (eventName === 'log') {
          const entry = data as SystemLogsResponse['items'][number]
          setLogsData((prev) => {
            if (!prev) {
              return {
                items: [entry],
                returned: 1,
                error_count: entry.level === 'ERROR' || entry.level === 'CRITICAL' ? 1 : 0,
                warning_count: entry.level === 'WARNING' ? 1 : 0,
                last_error:
                  entry.level === 'ERROR' || entry.level === 'CRITICAL'
                    ? {
                        id: entry.id,
                        ts: entry.ts,
                        category: entry.category,
                        event: entry.event,
                        message: entry.message,
                        path: entry.path,
                      }
                    : null,
                categories: [entry.category],
                log_file: '',
                can_clear: false,
              }
            }
            if (prev.items.some((r) => r.id === entry.id)) return prev
            const nextItems = [entry, ...prev.items].slice(0, 80)
            const isErr = entry.level === 'ERROR' || entry.level === 'CRITICAL'
            const isWarn = entry.level === 'WARNING'
            return {
              ...prev,
              items: nextItems,
              returned: nextItems.length,
              error_count: prev.error_count + (isErr ? 1 : 0),
              warning_count: prev.warning_count + (isWarn ? 1 : 0),
              last_error: isErr
                ? {
                    id: entry.id,
                    ts: entry.ts,
                    category: entry.category,
                    event: entry.event,
                    message: entry.message,
                    path: entry.path,
                  }
                : prev.last_error,
            }
          })
        }
      },
    })
      .catch(() => {
        // Closed or aborted cleanly
      })
      .finally(() => {
        if (alive) setLogStreamConnected(false)
      })

    return () => {
      alive = false
      ctrl.abort()
    }
  }, [showDiagnostics, liveStreamEnabled, logLevel, logCategory, committedLogQuery])

  // Real-time SSE stream for Agent collaboration jobs queue
  useEffect(() => {
    if (!showAgent || !liveStreamEnabled) {
      setJobStreamConnected(false)
      return
    }
    const ctrl = new AbortController()
    let alive = true
    void streamSSE('/api/v1/agent-bridge/jobs/stream?status=all&limit=12', {
      signal: ctrl.signal,
      onOpen: () => {
        if (alive) setJobStreamConnected(true)
      },
      onEvent: (eventName, data) => {
        if (!alive || eventName !== 'jobs' || !data || typeof data !== 'object') return
        const payload = data as { jobs?: BridgeJob[] }
        if (Array.isArray(payload.jobs)) {
          setJobs(payload.jobs)
        }
      },
    })
      .catch(() => {
        // Closed or aborted cleanly
      })
      .finally(() => {
        if (alive) setJobStreamConnected(false)
      })

    return () => {
      alive = false
      ctrl.abort()
    }
  }, [showAgent, liveStreamEnabled])

  const copyText = async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedKey(key)
      window.setTimeout(() => setCopiedKey((cur) => (cur === key ? '' : cur)), 1800)
    } catch {
      setStatusMsg({ ok: false, text: '浏览器限制了自动复制，请手动全选复制' })
    }
  }

  const updatePriority = async (
    nextMode: ExecutionMode,
    nextAgent: string,
    overrides?: { vision_agent?: string; reasoning_agent?: string },
  ) => {
    if (!config) return
    setSavingMode(true)
    setStatusMsg(null)
    try {
      const updated = await api.updateAgentBridgeConfig({
        ai_execution_mode: nextMode,
        preferred_agent: nextAgent,
        ...(overrides?.vision_agent !== undefined ? { vision_agent: overrides.vision_agent } : {}),
        ...(overrides?.reasoning_agent !== undefined ? { reasoning_agent: overrides.reasoning_agent } : {}),
      })
      setConfig((prev) =>
        prev
          ? {
              ...prev,
              ai_execution_mode: updated.ai_execution_mode,
              preferred_agent: updated.preferred_agent,
              preferred_agent_name: updated.preferred_agent_name,
              vision_agent: updated.vision_agent,
              vision_agent_effective: updated.vision_agent_effective,
              vision_agent_name: updated.vision_agent_name,
              reasoning_agent: updated.reasoning_agent,
              reasoning_agent_effective: updated.reasoning_agent_effective,
              reasoning_agent_name: updated.reasoning_agent_name,
            }
          : prev,
      )
      if (nextAgent !== 'any' && !overrides) {
        setTokenAgentKind(nextAgent)
        if (config.setup_snippets[nextAgent]) setSnippetTab(nextAgent)
      }
      await loadAll(true)
      window.dispatchEvent(new CustomEvent('lixi:agent-config-changed'))
      onModeChange?.(updated.ai_execution_mode, updated.preferred_agent_name)
      const splitActive = Boolean(updated.vision_agent || updated.reasoning_agent)
      setStatusMsg({
        ok: true,
        text: splitActive
          ? `已保存分流策略：识图走「${updated.vision_agent_name}」· 推理走「${updated.reasoning_agent_name}」`
          : `已保存全局 AI 路由策略：${MODE_OPTIONS.find((m) => m.value === updated.ai_execution_mode)?.label} · 默认 Agent：${updated.preferred_agent_name}`,
      })
    } catch (err) {
      setStatusMsg({ ok: false, text: err instanceof Error ? err.message : '更新 Agent 策略失败' })
    } finally {
      setSavingMode(false)
    }
  }

  const handleIssueToken = async () => {
    if (tokenSubjects.length === 0) {
      setStatusMsg({ ok: false, text: '请至少勾选一个授权学科' })
      return
    }
    setIssuing(true)
    setStatusMsg(null)
    try {
      const res = await api.issueAgentToken({
        agent_kind: tokenAgentKind,
        label: tokenLabel.trim() || undefined,
        subjects: tokenSubjects,
        can_write: tokenCanWrite,
      })
      setFreshToken({ token: res.token, agent_kind: res.agent_kind, notice: res.notice })
      setTokenLabel('')
      if (config?.setup_snippets[res.agent_kind]) setSnippetTab(res.agent_kind)
      await loadAll(true)
      window.dispatchEvent(new CustomEvent('lixi:agent-config-changed'))
      setStatusMsg({ ok: true, text: `已签发 ${res.agent_name} 专属令牌，全站 7 项 AI 调用现已统一路由至所选 Agent，下方配置模板已自动带入。` })
    } catch (err) {
      setStatusMsg({ ok: false, text: err instanceof Error ? err.message : '签发令牌失败' })
    } finally {
      setIssuing(false)
    }
  }

  const handleRevoke = async (id: number) => {
    setStatusMsg(null)
    try {
      await api.revokeAgentToken(id)
      await loadAll(true)
      window.dispatchEvent(new CustomEvent('lixi:agent-config-changed'))
      setStatusMsg({ ok: true, text: '已即时吊销该 Agent 令牌，外部调用将立即失效。' })
    } catch (err) {
      setStatusMsg({ ok: false, text: err instanceof Error ? err.message : '吊销失败' })
    }
  }

  const handleCancelJob = async (jobId: number) => {
    try {
      await api.cancelAgentJob(jobId)
      await loadAll(true)
    } catch (err) {
      setStatusMsg({ ok: false, text: err instanceof Error ? err.message : '取消任务失败' })
    }
  }

  const handleRetryJob = async (jobId: number) => {
    try {
      await api.retryAgentJob(jobId)
      await loadAll(true)
      setStatusMsg({ ok: true, text: `任务 #${jobId} 已重新入队，等待 Agent 接单。` })
    } catch (err) {
      setStatusMsg({ ok: false, text: err instanceof Error ? err.message : '重新入队失败' })
    }
  }

  const handleTestAgentRoute = async () => {
    setStatusMsg(null)
    try {
      const res = await api.testVision()
      setStatusMsg({ ok: res.ok, text: res.message })
    } catch (err) {
      setStatusMsg({ ok: false, text: err instanceof Error ? err.message : '连通性检测失败' })
    }
  }

  const handleOneClickActivate = async () => {
    if (!config) return
    const targetKind = config.preferred_agent === 'any' ? 'antigravity' : config.preferred_agent
    setIssuing(true)
    setStatusMsg(null)
    try {
      if (config.ai_execution_mode === 'api_first') {
        await api.updateAgentBridgeConfig({ ai_execution_mode: 'agent_first', preferred_agent: config.preferred_agent })
      }
      const res = await api.issueAgentToken({
        agent_kind: targetKind,
        label: `${config.preferred_agent_name.split('（')[0]} 全局接管`,
        subjects: ALL_SUBJECTS,
        can_write: true,
      })
      setFreshToken({ token: res.token, agent_kind: res.agent_kind, notice: res.notice })
      if (config.setup_snippets[res.agent_kind]) setSnippetTab(res.agent_kind)
      await loadAll(true)
      window.dispatchEvent(new CustomEvent('lixi:agent-config-changed'))
      setStatusMsg({
        ok: true,
        text: `已启用「${res.agent_name}」接管全站 7 项 AI 调用（免 API Key），请将下方配置粘贴到对应 Agent。`,
      })
    } catch (err) {
      setStatusMsg({ ok: false, text: err instanceof Error ? err.message : '一键启用失败' })
    } finally {
      setIssuing(false)
    }
  }

  const activeSnippet = useMemo(() => {
    if (!config) return null
    const raw = config.setup_snippets[snippetTab] || config.setup_snippets.antigravity
    if (!raw) return null
    const filled =
      freshToken && freshToken.agent_kind === snippetTab
        ? raw.snippet.split('<你的_LIXI_AGENT_TOKEN>').join(freshToken.token)
        : raw.snippet
    return { ...raw, snippet: filled }
  }, [config, snippetTab, freshToken])

  if (loading && !config) {
    return (
      <Card className="block p-6">
        <div className="flex items-center gap-2 text-sm text-slate-500">
          <RefreshCw className="w-4 h-4 animate-spin" />
          {section === 'diagnostics' ? '正在加载运行日志与系统自检…' : '正在加载 Agent 优先接入中心…'}
        </div>
      </Card>
    )
  }

  if (!config) return null

  const activeTokens = config.tokens.filter((t) => !t.revoked)
  const pendingJobs = jobs.filter((j) => j.status === 'pending' || j.status === 'claimed')

  return (
    <Card
      className={
        section === 'diagnostics'
          ? 'block p-5 space-y-4 border-slate-200 bg-white'
          : 'block p-6 space-y-6 border-teal-200/80 bg-gradient-to-b from-teal-50/35 to-white'
      }
    >
      {showAgent && (
        <>
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-teal-700 text-white flex items-center justify-center shrink-0 shadow-xs">
            <Bot className="w-5 h-5" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-bold text-slate-900">Agent 优先接入中心（免第三方 API Key）</h2>
              <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold bg-teal-100 text-teal-800 border border-teal-200">
                <Sparkles className="w-3 h-3" />
                推荐主力通道
              </span>
            </div>
            <p className="text-xs text-slate-600 mt-0.5">
              保留完整本地出卷、排版、验算与复核工作台，把 AI 变式、拍卷识图与知识提炼直接交给您选择的 Agent 执行
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Button variant="glass" size="sm" type="button" onClick={() => void handleTestAgentRoute()}>
            <CheckCircle2 className="w-3.5 h-3.5 text-teal-700" />
            测试 Agent 连通性
          </Button>
          <Button variant="glass" size="sm" type="button" onClick={() => void loadAll(true)}>
            <RefreshCw className="w-3.5 h-3.5" />
            刷新状态
          </Button>
        </div>
      </div>

      {/* Bidirectional Bridge Summary Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        <div className="rounded-xl border border-teal-200/80 bg-white/90 px-3.5 py-2.5 flex items-start gap-2.5">
          <div className="w-7 h-7 rounded-lg bg-teal-50 text-teal-700 border border-teal-200 flex items-center justify-center shrink-0 mt-0.5">
            <ArrowLeftRight className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <div className="text-xs font-bold text-slate-900">软件 → Agent（出向任务派发）</div>
            <p className="text-[11px] text-slate-600 mt-0.5 leading-snug">
              拍卷识图、情境变式、创新题、知识提炼、复核提示、步骤核对统一派发给所选 Agent，本地验算后回写工作台。
            </p>
          </div>
        </div>
        <div className="rounded-xl border border-indigo-200/80 bg-white/90 px-3.5 py-2.5 flex items-start gap-2.5">
          <div className="w-7 h-7 rounded-lg bg-indigo-50 text-indigo-700 border border-indigo-200 flex items-center justify-center shrink-0 mt-0.5">
            <Activity className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-xs font-bold text-slate-900">Agent → 软件（入向测试与操控）</span>
              <span className="rounded-full bg-indigo-100 text-indigo-800 px-2 py-0.5 text-[10px] font-semibold">
                {config.mcp_tool_count ?? 24} 个 MCP 工具
              </span>
            </div>
            <p className="text-[11px] text-slate-600 mt-0.5 leading-snug">
              外部 Agent 可主动查薄弱点、建/换/导草稿、查答卷、无副作用试判理科答案、运行一键自检并实时拉取脱敏报错日志。
            </p>
          </div>
        </div>
      </div>

      {/* 1. Execution Priority Mode */}
      <div className="space-y-2.5 rounded-2xl bg-white/90 border border-slate-200/90 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-xs font-semibold text-slate-800">1. 调用优先级（Agent 优先，传统 API 排后）</div>
          <span className="text-[11px] text-teal-700 font-medium">
            当前默认：{config.preferred_agent_name}
          </span>
        </div>
        <div role="radiogroup" aria-label="AI 调用优先级" className="grid grid-cols-1 sm:grid-cols-3 gap-2">
          {MODE_OPTIONS.map((opt) => {
            const active = config.ai_execution_mode === opt.value
            return (
              <Pressable
                key={opt.value}
                type="button"
                role="radio"
                aria-checked={active}
                disabled={savingMode}
                onClick={() => void updatePriority(opt.value, config.preferred_agent)}
                className={`rounded-xl px-3 py-2.5 text-xs font-semibold border transition-all text-center ${
                  active
                    ? 'bg-teal-700 text-white border-teal-700 shadow-xs'
                    : 'bg-slate-50/80 text-slate-700 border-slate-200 hover:border-teal-300'
                }`}
              >
                {opt.label}
              </Pressable>
            )
          })}
        </div>
        <p className="text-xs text-slate-500 leading-relaxed">{MODE_DESCRIPTIONS[config.ai_execution_mode]}</p>
      </div>

      {/* 2. Selectable Multi-Agent Picker */}
      <div className="space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-xs font-semibold text-slate-800">
            2. 选择默认承接任务的 Agent（支持随时切换）
          </div>
          <Button
            variant={config.preferred_agent === 'any' ? 'primary' : 'glass'}
            size="sm"
            type="button"
            disabled={savingMode}
            onClick={() => void updatePriority(config.ai_execution_mode, 'any')}
          >
            允许任意已接入 Agent 抢单
          </Button>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
          {config.agent_catalog.map((ag) => {
            const selected = config.preferred_agent === ag.id
            const agentTokens = activeTokens.filter((t) => t.agent_kind === ag.id)
            const isOnline = agentTokens.some((t) => t.online)
            return (
              <Pressable
                key={ag.id}
                type="button"
                disabled={savingMode}
                aria-pressed={selected}
                onClick={() => void updatePriority(config.ai_execution_mode, ag.id)}
                className={`text-left rounded-xl p-3.5 border transition-all flex flex-col justify-between gap-2 ${
                  selected
                    ? 'bg-teal-50/90 border-teal-600 ring-1 ring-teal-500/40 shadow-xs'
                    : 'bg-white border-slate-200 hover:border-teal-300'
                }`}
              >
                <div className="space-y-1">
                  <div className="flex items-center justify-between gap-1.5">
                    <span className="text-xs font-bold text-slate-900 truncate">{ag.name}</span>
                    {isOnline ? (
                      <span className="shrink-0 inline-flex items-center gap-1 rounded-full bg-emerald-100 text-emerald-800 px-2 py-0.5 text-[10px] font-semibold">
                        <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                        在线
                      </span>
                    ) : agentTokens.length > 0 ? (
                      <span className="shrink-0 rounded-full bg-sky-100 text-sky-800 px-2 py-0.5 text-[10px] font-semibold">
                        已授权
                      </span>
                    ) : selected ? (
                      <span className="shrink-0 rounded-full bg-teal-700 text-white px-2 py-0.5 text-[10px] font-semibold">
                        当前首选
                      </span>
                    ) : null}
                  </div>
                  <p className="text-[11px] text-slate-500 leading-snug">{ag.recommended_for}</p>
                </div>
                <div className="flex flex-wrap gap-1">
                  {ag.protocols.slice(0, 2).map((p) => (
                    <span
                      key={p}
                      className="rounded-md bg-slate-100 text-slate-600 px-1.5 py-0.5 text-[10px] font-medium"
                    >
                      {p}
                    </span>
                  ))}
                  {ag.supports_vision && (
                    <span className="rounded-md bg-indigo-50 text-indigo-700 px-1.5 py-0.5 text-[10px] font-medium">
                      识图拍卷
                    </span>
                  )}
                </div>
              </Pressable>
            )
          })}
        </div>
      </div>

      {/* 2.5 Global 7-Capability AI Routing Overview + Optional Vision/Reasoning Split */}
      <div className="space-y-3 rounded-2xl bg-white border border-teal-200/80 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <div className="text-xs font-semibold text-slate-900">
                全站 AI 调用统一路由总览（7 项能力共用上方所选 Agent，不仅限试卷）
              </div>
              {(config.vision_agent || config.reasoning_agent) && (
                <span className="rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200 px-2 py-0.5 text-[10px] font-semibold">
                  已启用识图/推理双路分流
                </span>
              )}
            </div>
            <p className="text-[11px] text-slate-500 mt-0.5">
              {config.global_routing_active
                ? config.vision_agent || config.reasoning_agent
                  ? `已生效：识图与拍卷走「${config.vision_agent_name}」，推理与命题走「${config.reasoning_agent_name}」，无需第三方 API Key。`
                  : `已生效：全站 7 项 AI 调用均自动走「${config.preferred_agent_name}」，无需第三方 API Key。`
                : '尚未为当前空间签发 Agent 令牌；点击右侧按钮一键启用，或切换至「仅用 Agent（0 API）」即可让全站 7 项 AI 调用立刻生效。'}
            </p>
          </div>
          {!config.global_routing_active && (
            <Button variant="primary" size="sm" type="button" disabled={issuing} onClick={() => void handleOneClickActivate()}>
              <Sparkles className="w-3.5 h-3.5" />
              {issuing ? '启用中…' : `一键启用 ${config.preferred_agent_name.split('（')[0]} 接管全站`}
            </Button>
          )}
        </div>

        <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-1.5">
            <span className="text-[11px] font-semibold text-slate-700">
              按任务分流（可选：识图类与推理类分开指定不同 Agent）
            </span>
            {(config.vision_agent || config.reasoning_agent) && (
              <button
                type="button"
                disabled={savingMode}
                onClick={() =>
                  void updatePriority(config.ai_execution_mode, config.preferred_agent, {
                    vision_agent: '',
                    reasoning_agent: '',
                  })
                }
                className="text-[11px] font-medium text-teal-700 hover:text-teal-900 underline underline-offset-2"
              >
                恢复全部跟随默认
              </button>
            )}
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div>
              <label className="block text-[11px] font-medium text-slate-600 mb-1.5">
                识图与拍卷类 Agent（自由拍卷、整班拍改、大题步骤图）
              </label>
              <Select
                aria-label="识图类 Agent"
                disabled={savingMode}
                value={config.vision_agent || ''}
                onChange={(e) =>
                  void updatePriority(config.ai_execution_mode, config.preferred_agent, {
                    vision_agent: e.target.value,
                  })
                }
                className="w-full text-xs"
              >
                <option value="">跟随全局默认（{config.preferred_agent_name}）</option>
                {config.agent_catalog.map((ag) => (
                  <option key={ag.id} value={ag.id}>
                    {ag.name}
                    {ag.supports_vision ? ' · 支持识图' : ''}
                  </option>
                ))}
                <option value="any">任意已接入 Agent</option>
              </Select>
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-600 mb-1.5">
                推理与命题类 Agent（AI 变式、创新压轴、教材蒸馏、复核提示）
              </label>
              <Select
                aria-label="推理类 Agent"
                disabled={savingMode}
                value={config.reasoning_agent || ''}
                onChange={(e) =>
                  void updatePriority(config.ai_execution_mode, config.preferred_agent, {
                    reasoning_agent: e.target.value,
                  })
                }
                className="w-full text-xs"
              >
                <option value="">跟随全局默认（{config.preferred_agent_name}）</option>
                {config.agent_catalog.map((ag) => (
                  <option key={ag.id} value={ag.id}>
                    {ag.name}
                  </option>
                ))}
                <option value="any">任意已接入 Agent</option>
              </Select>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          {(config.routing_matrix || []).map((row) => {
            const compactTarget = row.target_label.replace(/\s*[（(][^）)]*[）)]/g, '').trim()
            return (
              <div
                key={row.id}
                className={`flex flex-wrap sm:flex-nowrap items-center justify-between gap-2 rounded-xl border px-3 py-2 text-xs ${
                  row.route === 'agent'
                    ? 'bg-emerald-50/70 border-emerald-200'
                    : 'bg-slate-50/80 border-slate-200'
                }`}
              >
                <div className="min-w-0">
                  <div className="font-semibold text-slate-800 leading-snug">{row.label}</div>
                  <div className="text-[10px] text-slate-500">{row.module}</div>
                </div>
                <span
                  title={row.target_label}
                  className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                    row.route === 'agent'
                      ? 'bg-emerald-100 text-emerald-800'
                      : row.route === 'api_fallback'
                        ? 'bg-sky-100 text-sky-800'
                        : 'bg-slate-200 text-slate-600'
                  }`}
                >
                  {compactTarget}
                </span>
              </div>
            )
          })}
        </div>
      </div>

      {/* 2.8 Built-in Desktop Resident Worker Supervisor */}
      {workerStatus && workerStatus.supported && (
        <div className="space-y-3 rounded-2xl bg-white border border-slate-200/90 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <Bot className="w-4 h-4 text-teal-700 shrink-0" />
              <span className="text-xs font-semibold text-slate-900">
                桌面常驻自动接单 Worker（一键托管）
              </span>
              {workerStatus.running && workerStatus.ready ? (
                <>
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 text-emerald-800 px-2 py-0.5 text-[10px] font-semibold">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                    已连接 · PID {workerStatus.pid}
                  </span>
                  {workerStatus.matches_vision_route === false ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 text-amber-900 px-2 py-0.5 text-[10px] font-semibold">
                      路由未匹配当前识图（当前指向 {workerStatus.vision_agent_name || config.vision_agent_name}）
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 rounded-full bg-teal-100 text-teal-900 px-2 py-0.5 text-[10px] font-semibold">
                      可接当前识图任务
                    </span>
                  )}
                </>
              ) : workerStatus.running ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 text-amber-800 px-2 py-0.5 text-[10px] font-semibold">
                  <span className="w-1.5 h-1.5 rounded-full bg-amber-500 animate-pulse" />
                  启动中（等待首次心跳）· PID {workerStatus.pid}
                </span>
              ) : workerStatus.startup_error ? (
                <span className="rounded-full bg-rose-100 text-rose-700 px-2 py-0.5 text-[10px] font-semibold" title={workerStatus.startup_error}>
                  启动失败
                </span>
              ) : (
                <span className="rounded-full bg-slate-100 text-slate-600 px-2 py-0.5 text-[10px] font-semibold">
                  已停止
                </span>
              )}
              {(workerStatus.processed_count > 0 || workerStatus.failed_count > 0) && (
                <span className="text-[11px] text-slate-500 tabular-nums">
                  已回写 {workerStatus.processed_count} · 拦截/异常 {workerStatus.failed_count}
                </span>
              )}
            </div>
            <div className="flex items-center gap-1.5">
              {workerStatus.logs.length > 0 && (
                <Button
                  variant="glass"
                  size="sm"
                  type="button"
                  onClick={() => setWorkerLogsOpen((v) => !v)}
                >
                  {workerLogsOpen ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  {workerLogsOpen ? '收起输出' : `查看输出 (${workerStatus.logs.length})`}
                </Button>
              )}
              {workerStatus.can_control &&
                (workerStatus.running ? (
                  <Button
                    variant="secondary"
                    size="sm"
                    type="button"
                    disabled={workerBusy}
                    onClick={() => void handleStopWorker()}
                  >
                    <Square className="w-3.5 h-3.5 text-rose-600" />
                    {workerBusy ? '停止中…' : '停止 Worker'}
                  </Button>
                ) : (
                  <Button
                    variant="primary"
                    size="sm"
                    type="button"
                    disabled={workerBusy || !workerStatus.worker_script_found}
                    onClick={() => void handleStartWorker()}
                  >
                    <Play className="w-3.5 h-3.5" />
                    {workerBusy ? '启动中…' : '一键启动自动接单'}
                  </Button>
                ))}
            </div>
          </div>

          <p className="text-[11px] text-slate-500 leading-relaxed">
            启动后由本机桌面服务托管运行 <code className="font-mono text-slate-700">agent-bridge/worker.py</code>，
            自动签发临时分权令牌并通过进程环境变量传递（不落盘、停止即自动吊销），自动领取拍卷与变式任务并在失败时安全释放重试。
          </p>

          {workerStatus.running && workerStatus.matches_vision_route === false && (
            <div className="rounded-xl border border-amber-200 bg-amber-50/90 p-3 space-y-2 text-[11px] text-amber-950">
              <div className="flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                <div className="leading-relaxed">
                  {workerStatus.route_mismatch_hint ||
                    `托管 Worker（${workerStatus.agent_kind}）已连接，但当前拍卷识图路由指向「${workerStatus.vision_agent_name || config.vision_agent_name}」，上传试卷不会派发到此 Worker。`}
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2 pl-6">
                <Button
                  variant="secondary"
                  size="sm"
                  type="button"
                  disabled={savingMode || !workerStatus.agent_kind}
                  onClick={() =>
                    void updatePriority(config.ai_execution_mode, config.preferred_agent, {
                      vision_agent: workerStatus.agent_kind,
                    })
                  }
                >
                  仅将识图路由切至此 Worker
                </Button>
                <Button
                  variant="glass"
                  size="sm"
                  type="button"
                  disabled={savingMode}
                  onClick={() => void updatePriority(config.ai_execution_mode, 'any', { vision_agent: '', reasoning_agent: '' })}
                >
                  允许任意已接入 Agent 抢单
                </Button>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div>
              <label className="block text-[11px] font-medium text-slate-600 mb-1">本机执行处理器</label>
              <Select
                aria-label="托管 Worker 处理器"
                disabled={workerBusy || workerStatus.running}
                value={workerRunner}
                onChange={(e) => setWorkerRunner(e.target.value as 'codex' | 'gemini' | 'claude' | 'exec')}
                className="w-full text-xs"
              >
                <option value="codex">
                  Codex CLI {workerStatus.detected_clis.codex ? '（已检测到）' : '（未检测到）'}
                </option>
                <option value="gemini">
                  Gemini CLI {workerStatus.detected_clis.gemini ? '（已检测到）' : '（未检测到）'}
                </option>
                <option value="claude">
                  Claude Code CLI {workerStatus.detected_clis.claude ? '（已检测到）' : '（未检测到）'}
                </option>
                <option value="exec">自定义本地命令（--exec）</option>
              </Select>
            </div>
            {workerRunner === 'exec' ? (
              <div>
                <label className="block text-[11px] font-medium text-slate-600 mb-1">
                  自定义处理器命令（从 stdin 读任务 JSON，向 stdout 写结果 JSON）
                </label>
                <Input
                  aria-label="自定义 Worker 命令"
                  disabled={workerBusy || workerStatus.running}
                  value={workerExecCmd}
                  onChange={(e) => setWorkerExecCmd(e.target.value)}
                  placeholder="例如：python my_handler.py"
                  className="w-full text-xs font-mono"
                />
              </div>
            ) : (
              <div className="flex items-end">
                <div className="flex flex-wrap gap-1.5 text-[11px]">
                  {(['codex', 'gemini', 'claude'] as const).map((cli) => (
                    <span
                      key={cli}
                      className={`rounded-full px-2.5 py-1 border font-medium ${
                        workerStatus.detected_clis[cli]
                          ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                          : 'bg-slate-50 text-slate-400 border-slate-200'
                      }`}
                    >
                      {cli} {workerStatus.detected_clis[cli] ? '✓ 已就绪' : '未安装'}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>

          {workerLogsOpen && workerStatus.logs.length > 0 && (
            <pre className="max-h-48 overflow-auto rounded-xl bg-slate-900 text-slate-100 p-3 text-[11px] leading-relaxed font-mono">
              {workerStatus.logs.map((row) => `[${row.ts}] ${row.line}`).join('\n')}
            </pre>
          )}
        </div>
      )}

      {/* 3. Issue & Manage Scoped Tokens */}
      <div className="space-y-3 rounded-2xl bg-white border border-slate-200/90 p-4">
        <div className="flex items-center gap-2">
          <KeyRound className="w-4 h-4 text-teal-700" />
          <div className="text-xs font-semibold text-slate-800">
            3. 签发分权 Agent 令牌（按教学空间与学科隔离，可随时一键吊销）
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-[11px] font-medium text-slate-600 mb-1.5">目标 Agent 平台</label>
            <Select
              aria-label="令牌目标 Agent"
              value={tokenAgentKind}
              onChange={(e) => {
                setTokenAgentKind(e.target.value)
                if (config.setup_snippets[e.target.value]) setSnippetTab(e.target.value)
              }}
              className="w-full text-xs"
            >
              {config.agent_catalog.map((ag) => (
                <option key={ag.id} value={ag.id}>
                  {ag.name}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <label className="block text-[11px] font-medium text-slate-600 mb-1">备注名称（可选）</label>
            <Input
              aria-label="Agent 令牌备注"
              type="text"
              value={tokenLabel}
              onChange={(e) => setTokenLabel(e.target.value)}
              placeholder="例如：办公室 Antigravity / 家里 Codex"
              className="w-full text-xs"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] text-slate-500 mr-1">授权学科：</span>
            {ALL_SUBJECTS.map((s) => {
              const active = tokenSubjects.includes(s)
              return (
                <Pressable
                  key={s}
                  type="button"
                  onClick={() =>
                    setTokenSubjects((prev) => (prev.includes(s) ? prev.filter((x) => x !== s) : [...prev, s]))
                  }
                  className={`px-2.5 py-1 rounded-full text-[11px] font-medium border transition-colors ${
                    active
                      ? 'bg-teal-700 text-white border-teal-700'
                      : 'bg-slate-50 text-slate-600 border-slate-200'
                  }`}
                >
                  {SUBJECT_META[s].label}
                </Pressable>
              )
            })}
          </div>
          <label className="inline-flex items-center gap-2 text-[11px] text-slate-700 cursor-pointer">
            <Switch checked={tokenCanWrite} onChange={(e) => setTokenCanWrite(e.target.checked)} />
            <span>允许验算后写回草稿 / 待复核队列</span>
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="primary" size="sm" type="button" disabled={issuing} onClick={handleIssueToken}>
            <Shield className="w-3.5 h-3.5" />
            {issuing ? '签发中…' : '签发 Agent 令牌'}
          </Button>
          <span className="text-[11px] text-slate-500">
            数据库仅存 SHA-256 哈希；完整备份导出时自动剔除所有令牌
          </span>
        </div>

        {freshToken && (
          <div className="rounded-xl border border-emerald-300 bg-emerald-50/90 p-3 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-bold text-emerald-900">新签发令牌（仅展示一次，请立即复制）</span>
              <Button
                variant="primary"
                size="sm"
                type="button"
                onClick={() => void copyText('fresh-token', freshToken.token)}
              >
                {copiedKey === 'fresh-token' ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                {copiedKey === 'fresh-token' ? '已复制' : '复制令牌'}
              </Button>
            </div>
            <code className="block w-full break-all rounded-lg bg-white border border-emerald-200 px-3 py-2 text-xs font-mono text-slate-900">
              {freshToken.token}
            </code>
          </div>
        )}

        {/* Active & Revoked Token List */}
        {config.tokens.length > 0 && (
          <div className="space-y-1.5 pt-2 border-t border-slate-100">
            <div className="text-[11px] font-semibold text-slate-600">已签发的接入令牌（{activeTokens.length} 个生效）</div>
            <div className="space-y-1.5">
              {config.tokens.slice(0, 8).map((tok) => (
                <div
                  key={tok.id}
                  className={`flex flex-wrap items-center justify-between gap-2 rounded-xl border px-3 py-2 text-xs ${
                    tok.revoked ? 'bg-slate-50/70 border-slate-200 opacity-60' : 'bg-slate-50/60 border-slate-200'
                  }`}
                >
                  <div className="min-w-0 space-y-0.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-semibold text-slate-900">{tok.label}</span>
                      <span className="font-mono text-[11px] text-slate-500">{tok.token_prefix}</span>
                      <span className="rounded-full bg-white border border-slate-200 px-2 py-0.5 text-[10px] text-slate-600">
                        {tok.agent_name}
                      </span>
                      {tok.revoked ? (
                        <span className="rounded-full bg-rose-100 text-rose-700 px-2 py-0.5 text-[10px] font-semibold">
                          已吊销
                        </span>
                      ) : tok.online ? (
                        <span className="rounded-full bg-emerald-100 text-emerald-700 px-2 py-0.5 text-[10px] font-semibold">
                          在线
                        </span>
                      ) : null}
                    </div>
                    <div className="text-[11px] text-slate-500">
                      学科：{tok.subjects.map((s) => SUBJECT_META[s]?.label || s).join('、')} ·{' '}
                      {tok.can_write ? '可验算回写' : '仅只读'}
                    </div>
                  </div>
                  {!tok.revoked && (
                    <Button variant="ghost" size="sm" type="button" onClick={() => void handleRevoke(tok.id)}>
                      <Trash2 className="w-3.5 h-3.5 text-rose-600" />
                      吊销
                    </Button>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* 4. Copyable Per-Agent Setup Snippets */}
      <div className="space-y-3 rounded-2xl bg-white border border-slate-200/90 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Terminal className="w-4 h-4 text-slate-700" />
            <span className="text-xs font-semibold text-slate-800">4. 一键复制各平台接入配置</span>
          </div>
          {activeSnippet && (
            <Button
              variant="glass"
              size="sm"
              type="button"
              onClick={() => void copyText('snippet', activeSnippet.snippet)}
            >
              {copiedKey === 'snippet' ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
              {copiedKey === 'snippet' ? '已复制配置' : '复制配置'}
            </Button>
          )}
        </div>

        <div className="flex flex-wrap gap-1.5">
          {Object.keys(config.setup_snippets).map((k) => {
            const name = config.agent_catalog.find((a) => a.id === k)?.name || k
            const active = snippetTab === k
            return (
              <Pressable
                key={k}
                type="button"
                onClick={() => setSnippetTab(k)}
                className={`px-2.5 py-1 rounded-full text-[11px] font-medium border transition-colors ${
                  active
                    ? 'bg-slate-900 text-white border-slate-900'
                    : 'bg-slate-50 text-slate-600 border-slate-200 hover:border-slate-300'
                }`}
              >
                {name.split('（')[0]}
              </Pressable>
            )
          })}
        </div>

        {activeSnippet && (
          <div className="space-y-1.5">
            <div className="text-[11px] text-slate-500">{activeSnippet.title}</div>
            <pre className="overflow-x-auto rounded-xl bg-slate-900 text-slate-100 p-3.5 text-[11px] leading-relaxed font-mono">
              {activeSnippet.snippet}
            </pre>
          </div>
        )}

        <div className="flex flex-wrap gap-2 text-[11px] text-slate-500 pt-1">
          <span>MCP HTTP: <code className="font-mono text-slate-700">{config.endpoints.mcp_http}</code></span>
          <span>·</span>
          <span>OpenAPI 插件: <code className="font-mono text-slate-700">{config.endpoints.openapi_plugin}</code></span>
        </div>
      </div>

      {/* 5. Recent Collaboration Jobs */}
      {jobs.length > 0 && (
        <div className="space-y-2 rounded-2xl bg-white border border-slate-200/90 p-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-slate-800">
                最近 Agent 协作任务（待处理 {pendingJobs.length} 条）
              </span>
              {jobStreamConnected && (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 px-2 py-0.5 text-[10px] font-medium">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                  实时推送
                </span>
              )}
            </div>
            <span className="text-[11px] text-slate-500">工作台派发与 Agent 回写实时同步</span>
          </div>
          <div className="space-y-1.5">
            {jobs.slice(0, 5).map((j) => (
              <div
                key={j.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200/80 bg-slate-50/70 px-3 py-2 text-xs"
              >
                <div className="min-w-0 space-y-0.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono font-bold text-slate-800">#{j.id}</span>
                    <span className="font-medium text-slate-700">
                      {j.job_type === 'ai_variant'
                        ? '情境变式'
                        : j.job_type === 'grade_submission'
                          ? '拍卷批改'
                          : j.job_type === 'review_hints'
                            ? '采分点核验'
                            : j.job_type === 'innovate_question'
                              ? '校本创新题'
                              : j.job_type === 'distill_card'
                                ? '教材提炼'
                                : '步骤核对'}
                    </span>
                    <span className="text-slate-500">→ {j.target_agent_name}</span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        j.status === 'completed'
                          ? 'bg-emerald-100 text-emerald-800'
                          : j.status === 'rejected'
                            ? 'bg-rose-100 text-rose-800'
                            : j.status === 'cancelled'
                              ? 'bg-slate-200 text-slate-600'
                              : 'bg-teal-100 text-teal-800'
                      }`}
                    >
                      {j.status === 'pending'
                        ? '等待 Agent 接单'
                        : j.status === 'claimed'
                          ? 'Agent 处理中'
                          : j.status === 'completed'
                            ? '已验算回写'
                            : j.status === 'rejected'
                              ? '失败待重试'
                              : '已取消'}
                    </span>
                  </div>
                  {j.validation_error && (
                    <div className="text-[11px] text-rose-700">上次校验提示：{j.validation_error}</div>
                  )}
                </div>
                <div className="flex items-center gap-1.5">
                  {(j.status === 'pending' || j.status === 'claimed') && (
                    <>
                      <Button
                        variant="glass"
                        size="sm"
                        type="button"
                        onClick={() => void copyText(`job-${j.id}`, j.prompt)}
                      >
                        {copiedKey === `job-${j.id}` ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                        {copiedKey === `job-${j.id}` ? '已复制指令' : '复制指令'}
                      </Button>
                      <Button variant="ghost" size="sm" type="button" onClick={() => void handleCancelJob(j.id)}>
                        取消
                      </Button>
                    </>
                  )}
                  {(j.status === 'rejected' || j.status === 'cancelled') && (
                    <Button variant="glass" size="sm" type="button" onClick={() => void handleRetryJob(j.id)}>
                      <RefreshCw className="w-3 h-3" />
                      重新入队
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
        </>
      )}

      {showDiagnostics && (
      <div className={section === 'diagnostics' ? 'space-y-4' : 'space-y-3 rounded-2xl bg-white border border-slate-200/90 p-4'}>
        <div className="flex flex-wrap items-start justify-between gap-2.5">
          <div className="flex items-start gap-2">
            <FileText className="w-4 h-4 text-teal-700 mt-0.5 shrink-0" />
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-semibold text-slate-900">
                  {section === 'diagnostics'
                    ? '实时运行日志与一键自检（排查报错 / Agent 联调）'
                    : '6. 实时运行日志与一键自检（排查报错 / Agent 联调）'}
                </span>
                <span
                  className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                    (logsData?.error_count ?? 0) > 0
                      ? 'bg-rose-100 text-rose-800'
                      : 'bg-emerald-100 text-emerald-800'
                  }`}
                >
                  错误 {logsData?.error_count ?? 0}
                </span>
                <span
                  className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                    (logsData?.warning_count ?? 0) > 0
                      ? 'bg-amber-100 text-amber-800'
                      : 'bg-slate-100 text-slate-600'
                  }`}
                >
                  告警 {logsData?.warning_count ?? 0}
                </span>
                <button
                  type="button"
                  onClick={() => setLiveStreamEnabled((v) => !v)}
                  className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold border transition-colors ${
                    liveStreamEnabled && logStreamConnected
                      ? 'bg-teal-50 text-teal-800 border-teal-200'
                      : liveStreamEnabled
                        ? 'bg-sky-50 text-sky-800 border-sky-200'
                        : 'bg-slate-100 text-slate-500 border-slate-200'
                  }`}
                  title="开启或暂停 SSE 实时日志与任务推送流"
                >
                  <span
                    className={`w-1.5 h-1.5 rounded-full ${
                      liveStreamEnabled && logStreamConnected
                        ? 'bg-emerald-500 animate-pulse'
                        : liveStreamEnabled
                          ? 'bg-sky-500'
                          : 'bg-slate-400'
                    }`}
                  />
                  {liveStreamEnabled ? (logStreamConnected ? '实时流已连接' : '连接实时流…') : '实时流已暂停'}
                </button>
              </div>
              <p className="text-[11px] text-slate-500 mt-0.5">
                自动记录 HTTP 异常、MCP 工具调用与系统告警，令牌/API Key/密码落盘前强制脱敏；外部 Agent 也可通过{' '}
                <code className="font-mono text-slate-700">lixi_tail_logs</code> /{' '}
                <code className="font-mono text-slate-700">lixi_run_self_check</code> 直接读取。
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <Button
              variant="primary"
              size="sm"
              type="button"
              disabled={checkingSelf}
              onClick={() => void handleRunSelfCheck()}
            >
              <Activity className={`w-3.5 h-3.5 ${checkingSelf ? 'animate-pulse' : ''}`} />
              {checkingSelf ? '自检中…' : '一键系统自检'}
            </Button>
            <Button
              variant="glass"
              size="sm"
              type="button"
              disabled={logsLoading}
              onClick={() => void loadLogs()}
            >
              <RefreshCw className={`w-3.5 h-3.5 ${logsLoading ? 'animate-spin' : ''}`} />
              刷新日志
            </Button>
            <Button variant="glass" size="sm" type="button" onClick={() => void handleCopyDiagSummary()}>
              {copiedKey === 'diag-summary' ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
              {copiedKey === 'diag-summary' ? '已复制摘要' : '复制诊断摘要'}
            </Button>
            {logsData?.can_clear && (
              <Button variant="ghost" size="sm" type="button" onClick={() => void handleClearLogs()}>
                <Trash2 className="w-3.5 h-3.5 text-slate-500" />
                清空面板
              </Button>
            )}
          </div>
        </div>

        {/* Self-check results grid */}
        {selfCheck && (
          <div className="rounded-xl border border-slate-200/80 bg-slate-50/80 p-3 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-semibold text-slate-800">
                自检报告（v{selfCheck.version} · 总耗时 {selfCheck.duration_ms} ms · 只读无副作用）
              </span>
              <span
                className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                  selfCheck.ok ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'
                }`}
              >
                通过 {selfCheck.summary.passed} · 告警 {selfCheck.summary.warned} · 失败 {selfCheck.summary.failed}
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
              {selfCheck.checks.map((chk) => (
                <div
                  key={chk.id}
                  className={`rounded-lg border px-2.5 py-2 text-[11px] flex items-start gap-2 ${
                    chk.status === 'pass'
                      ? 'bg-white border-emerald-200/80 text-slate-700'
                      : chk.status === 'warn'
                        ? 'bg-amber-50/70 border-amber-200 text-amber-900'
                        : 'bg-rose-50/80 border-rose-200 text-rose-900'
                  }`}
                >
                  {chk.status === 'pass' ? (
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  ) : chk.status === 'warn' ? (
                    <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0 mt-0.5" />
                  ) : (
                    <XCircle className="w-3.5 h-3.5 text-rose-600 shrink-0 mt-0.5" />
                  )}
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-1 font-semibold text-slate-900">
                      <span className="truncate">{chk.label}</span>
                      <span className="font-mono text-[10px] text-slate-400 shrink-0">{chk.duration_ms}ms</span>
                    </div>
                    <div className="text-[11px] text-slate-600 leading-snug mt-0.5">{chk.detail}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Log Filters */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
          <Select
            aria-label="日志级别过滤"
            value={logLevel}
            onChange={(e) => {
              const next = e.target.value as 'DEBUG' | 'INFO' | 'WARNING' | 'ERROR'
              setLogLevel(next)
              void loadLogs({ level: next })
            }}
            className="w-full text-xs"
          >
            {LOG_LEVEL_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </Select>
          <Select
            aria-label="日志分类过滤"
            value={logCategory}
            onChange={(e) => {
              const next = e.target.value
              setLogCategory(next)
              void loadLogs({ category: next })
            }}
            className="w-full text-xs"
          >
            {LOG_CATEGORY_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </Select>
          <div className="flex gap-1.5">
            <Input
              aria-label="检索运行日志关键词"
              type="text"
              value={logQuery}
              onChange={(e) => setLogQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  logQueryCommittedRef.current = logQuery
                  setCommittedLogQuery(logQuery)
                  void loadLogs({ q: logQuery })
                }
              }}
              placeholder="搜报错、接口路径或 request_id…"
              className="w-full text-xs"
            />
            <Button
              variant="glass"
              size="sm"
              type="button"
              className="shrink-0 whitespace-nowrap"
              onClick={() => {
                logQueryCommittedRef.current = logQuery
                setCommittedLogQuery(logQuery)
                void loadLogs({ q: logQuery })
              }}
            >
              检索
            </Button>
          </div>
        </div>

        {/* Log Entries */}
        <div className="max-h-72 overflow-y-auto rounded-xl border border-slate-200 bg-slate-950 text-slate-100 p-2.5 space-y-1.5 font-mono text-[11px]">
          {!logsData || logsData.items.length === 0 ? (
            <div className="py-6 text-center text-slate-400 font-sans text-xs">
              当前筛选条件下暂无运行日志或报错。所有敏感凭据（令牌 / API Key / JWT）均已在写入前自动脱敏。
            </div>
          ) : (
            logsData.items.map((row) => {
              const expanded = Boolean(expandedLogIds[row.id])
              const timeStr = row.ts ? row.ts.slice(11, 19) : '--:--:--'
              const levelCls =
                row.level === 'ERROR' || row.level === 'CRITICAL'
                  ? 'bg-rose-500/20 text-rose-300 border-rose-500/40'
                  : row.level === 'WARNING'
                    ? 'bg-amber-500/20 text-amber-300 border-amber-500/40'
                    : row.level === 'DEBUG'
                      ? 'bg-slate-700/80 text-slate-300 border-slate-600'
                      : 'bg-teal-500/20 text-teal-300 border-teal-500/40'
              return (
                <div
                  key={row.id}
                  className="rounded-lg bg-slate-900/90 border border-slate-800 px-2.5 py-1.5 space-y-1"
                >
                  <div className="flex flex-wrap items-center gap-1.5 leading-snug">
                    <span className="text-slate-500">{timeStr}</span>
                    <span className={`rounded px-1.5 py-0.5 text-[10px] font-bold border ${levelCls}`}>
                      {row.level}
                    </span>
                    <span className="rounded bg-slate-800 text-slate-300 px-1.5 py-0.5 text-[10px]">
                      {row.category}
                    </span>
                    {row.status_code != null && (
                      <span
                        className={`text-[10px] font-semibold ${
                          row.status_code >= 500
                            ? 'text-rose-400'
                            : row.status_code >= 400
                              ? 'text-amber-300'
                              : 'text-emerald-400'
                        }`}
                      >
                        HTTP {row.status_code}
                      </span>
                    )}
                    {row.duration_ms != null && (
                      <span className="text-[10px] text-slate-400">{row.duration_ms}ms</span>
                    )}
                    {row.request_id && (
                      <span className="text-[10px] text-slate-500">req:{row.request_id}</span>
                    )}
                    <span className="text-slate-100 font-sans text-[11px] break-all flex-1 min-w-[160px]">
                      {row.message}
                    </span>
                    {row.detail && (
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedLogIds((prev) => ({ ...prev, [row.id]: !prev[row.id] }))
                        }
                        className="inline-flex items-center gap-0.5 text-[10px] text-teal-300 hover:text-teal-200 font-sans shrink-0"
                      >
                        {expanded ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                        {expanded ? '收起堆栈' : '查看详情'}
                      </button>
                    )}
                  </div>
                  {expanded && row.detail && (
                    <pre className="mt-1 whitespace-pre-wrap break-all rounded bg-slate-950/90 border border-slate-800 p-2 text-[10px] text-slate-300 leading-relaxed">
                      {row.detail}
                    </pre>
                  )}
                </div>
              )
            })
          )}
        </div>

        {logsData?.log_file && (
          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
            <span>
              本地脱敏轮转日志（上限 6 MB 自动回滚）：
              <code className="font-mono text-slate-700 ml-1 break-all">{logsData.log_file}</code>
            </span>
            <span>CLI 快速查看：cli.py logs --level WARNING</span>
          </div>
        )}
      </div>
      )}

      {statusMsg && (
        <div
          role="status"
          className={`flex items-start gap-2 text-xs p-3 rounded-xl border ${
            statusMsg.ok
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-700'
          }`}
        >
          {statusMsg.ok ? (
            <CheckCircle2 className="w-4 h-4 shrink-0" />
          ) : (
            <XCircle className="w-4 h-4 shrink-0" />
          )}
          <span>{statusMsg.text}</span>
        </div>
      )}
    </Card>
  )
}
