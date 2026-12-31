import { CheckCircle2, Cpu, GraduationCap, Loader2, RefreshCw, ScanLine, ShieldCheck, XCircle } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import { STAGE_LABELS, SUBJECT_META, type StageType, type SubjectType } from '../types'
import { AgentBridgePanel, type ExecutionMode } from './AgentBridgePanel'
import { Button, Card, Input, Pressable, Select, Switch } from './ui'

const ALL_SUBJECTS: SubjectType[] = ['math', 'physics', 'chemistry', 'biology']
const ALL_STAGES: StageType[] = ['junior', 'senior']

type ProviderItem = {
  id: string
  name: string
  base_url: string
  default_model: string
  suggested_models: string[]
  has_api_key: boolean
  key_env_hint: string
  supports_vision: boolean
  note: string
}

type ModelOption = {
  id: string
  label: string
  vision: boolean
  recommended: boolean
}

export function CloudApiSettingsCard({
  aiMode = 'agent_first',
  preferredAgentName = 'Antigravity',
}: {
  aiMode?: ExecutionMode
  preferredAgentName?: string
}) {
  const [usage, setUsage] = useState('')
  const [providers, setProviders] = useState<ProviderItem[]>([])
  const [providerId, setProviderId] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [model, setModel] = useState('')
  const [hasKey, setHasKey] = useState(false)
  const [models, setModels] = useState<ModelOption[]>([])
  const [modelsSource, setModelsSource] = useState<'live' | 'preset'>('preset')
  const [modelsMsg, setModelsMsg] = useState('')
  const [loadingModels, setLoadingModels] = useState(false)
  const [customModelMode, setCustomModelMode] = useState(false)
  const [localOcr, setLocalOcr] = useState<{
    configured: boolean
    provider: string
    endpoint: string | null
  } | null>(null)
  const [testing, setTesting] = useState(false)
  const [saving, setSaving] = useState(false)
  const [result, setResult] = useState<{ ok: boolean; message: string } | null>(null)
  const fetchTicketRef = useRef(0)

  const loadModelsForProvider = async (
    targetProviderId: string,
    preferredModel?: string,
    defaultFallback?: string,
  ) => {
    const ticket = ++fetchTicketRef.current
    setLoadingModels(true)
    setModelsMsg('')
    try {
      const res = await api.getAIModels(targetProviderId)
      if (ticket !== fetchTicketRef.current) return
      setModels(res.models)
      setModelsSource(res.source)
      setModelsMsg(res.message)
      setHasKey(res.has_api_key)
      setBaseUrl(res.base_url)
      const list = res.models.map((m) => m.id)
      const keep = (preferredModel || '').trim()
      if (keep && list.includes(keep)) {
        setModel(keep)
      } else if (defaultFallback && list.includes(defaultFallback)) {
        setModel(defaultFallback)
      } else if (list.length > 0) {
        setModel(list[0])
      } else if (keep) {
        setModel(keep)
      }
    } catch (err) {
      if (ticket !== fetchTicketRef.current) return
      setModelsMsg(err instanceof Error ? err.message : '拉取可用模型失败')
    } finally {
      if (ticket === fetchTicketRef.current) setLoadingModels(false)
    }
  }

  useEffect(() => {
    api.getAISettings().then((data) => {
      setUsage(
        '本月视觉服务调用 ' +
          data.calls +
          (data.limit ? ' / ' + data.limit : '') +
          ' 次，累计 ' +
          data.pages +
          ' 页（含测试和失败请求）',
      )
      setHasKey(data.has_api_key)
      setProviders(data.providers || [])
      const activePid = data.provider_id || data.providers?.[0]?.id || 'dashscope'
      setProviderId(activePid)
      setBaseUrl(data.effective_base_url)
      setModel(data.effective_model)
      setLocalOcr(data.local_ocr || null)
      void loadModelsForProvider(activePid, data.effective_model)
    })
  }, [])

  const activeProvider = providers.find((p) => p.id === providerId)
  const visionModels = models.filter((m) => m.vision)
  const otherModels = models.filter((m) => !m.vision)
  const modelInList = models.some((m) => m.id === model)

  const handleProviderChange = (nextId: string) => {
    setProviderId(nextId)
    setResult(null)
    setCustomModelMode(false)
    const found = providers.find((p) => p.id === nextId)
    if (found) {
      setBaseUrl(found.base_url)
      setHasKey(found.has_api_key)
      setModel(found.default_model)
      void loadModelsForProvider(nextId, undefined, found.default_model)
    } else {
      void loadModelsForProvider(nextId)
    }
  }

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    setResult(null)
    try {
      await api.updateAISettings({
        provider_id: providerId || undefined,
        vision_base_url: baseUrl,
        vision_model: model,
      })
      setResult({
        ok: true,
        message: `工作空间模型配置已保存（${activeProvider?.name || providerId} · ${model}）`,
      })
    } catch (err) {
      setResult({ ok: false, message: err instanceof Error ? err.message : '保存失败' })
    } finally {
      setSaving(false)
    }
  }

  const handleTest = async () => {
    setTesting(true)
    setResult(null)
    try {
      const res = await api.testVision(
        {
          provider_id: providerId || undefined,
          vision_base_url: baseUrl,
          vision_model: model,
        },
        { forceApi: true },
      )
      setResult({ ok: res.ok, message: res.message })
    } catch (err) {
      setResult({ ok: false, message: err instanceof Error ? err.message : '测试失败' })
    } finally {
      setTesting(false)
    }
  }

  return (
    <Card className="block p-6 space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <Cpu className="w-5 h-5 text-slate-700" />
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                可选兜底：传统 API Key 多模态模型与本地 OCR
              </h2>
              <p className="text-xs text-slate-500">
                {aiMode === 'api_first'
                  ? '当前为 API 优先模式：拍卷批改与变式将优先使用下方配置的模型供应商。'
                  : `当前为 ${aiMode === 'agent_only' ? '仅用 Agent' : 'Agent 优先'} 模式（默认 ${preferredAgentName}），此处 API Key 可不填写，仅作离线/直连兜底或挂载本地 OCR。`}
              </p>
            </div>
          </div>
          {aiMode !== 'api_first' && (
            <span className="inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-medium bg-slate-100 text-slate-600 border border-slate-200">
              兜底通道 · 可选
            </span>
          )}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
          <div className="px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between gap-2">
            <span className="text-slate-600">当前供应商 API Key</span>
            <span className={hasKey ? 'text-emerald-700 font-semibold' : 'text-sky-700 font-semibold'}>
              {hasKey
                ? '已安全配置'
                : `未配置 (${activeProvider?.key_env_hint || 'VISION_API_KEY'})`}
            </span>
          </div>
          <div className="px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between gap-2">
            <span className="text-slate-600 inline-flex items-center gap-1">
              <ScanLine className="w-3.5 h-3.5" /> 本地 OCR 双通道
            </span>
            <span className={localOcr?.configured ? 'text-emerald-700 font-semibold' : 'text-slate-500'}>
              {localOcr?.configured ? `已连接 (${localOcr.provider})` : '未挂载 (可选配 LOCAL_OCR_URL)'}
            </span>
          </div>
        </div>

        <p className="text-xs text-slate-500">{usage}</p>
        <form onSubmit={handleSave} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="min-w-0">
              <label className="block text-xs font-medium text-slate-600 mb-1.5">模型供应商</label>
              <Select
                aria-label="模型供应商"
                value={providerId}
                onChange={(e) => handleProviderChange(e.target.value)}
                className="w-full"
              >
                {providers.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                    {p.has_api_key ? ' · 已配置 Key' : ''}
                  </option>
                ))}
              </Select>
              {activeProvider?.note && (
                <p className="text-[11px] text-slate-500 mt-1.5">{activeProvider.note}</p>
              )}
            </div>

            <div className="min-w-0">
              <label className="block text-xs font-medium text-slate-600 mb-1.5">
                OpenAI 兼容服务地址
              </label>
              <Input
                type="text"
                value={baseUrl}
                readOnly
                title="服务地址随所选内置供应商自动切换，私有化部署可在环境变量中配置 VISION_BASE_URL"
                className="w-full text-xs font-mono bg-slate-50/80 text-slate-600"
              />
              <p className="text-[11px] text-slate-400 mt-1.5">
                已按白名单校验地址安全，支持多供应商环境变量隔离 Key。
              </p>
            </div>
          </div>

          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <label className="text-xs font-medium text-slate-600">可用模型</label>
                <span
                  className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium border ${
                    modelsSource === 'live'
                      ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                      : 'bg-slate-100 text-slate-600 border-slate-200'
                  }`}
                >
                  {loadingModels
                    ? '拉取中…'
                    : modelsSource === 'live'
                      ? `实时获取 · ${models.length} 个`
                      : `推荐预设 · ${models.length} 个`}
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <Button
                  variant="glass"
                  size="sm"
                  type="button"
                  disabled={loadingModels || !providerId}
                  onClick={() => void loadModelsForProvider(providerId, model)}
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${loadingModels ? 'animate-spin' : ''}`} />
                  刷新可用模型
                </Button>
                <Button
                  variant="glass"
                  size="sm"
                  type="button"
                  onClick={() => setCustomModelMode((v) => !v)}
                >
                  {customModelMode ? '返回下拉选择' : '手动输入 ID'}
                </Button>
              </div>
            </div>

            {customModelMode ? (
              <Input
                aria-label="自定义模型 ID"
                type="text"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                placeholder="输入该供应商支持的模型 ID，例如 qwen3-vl-plus"
                className="w-full text-sm font-mono"
              />
            ) : (
              <Select
                aria-label="视觉模型"
                value={model}
                disabled={loadingModels && !models.length}
                onChange={(e) => setModel(e.target.value)}
                className="w-full text-[13.5px]"
              >
                {!modelInList && model && <option value={model}>{model}（当前配置）</option>}
                {visionModels.length > 0 && otherModels.length > 0 ? (
                  <>
                    <optgroup label="视觉 / 多模态模型（推荐拍卷）">
                      {visionModels.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.id}
                          {m.recommended ? ' · 推荐' : ''}
                        </option>
                      ))}
                    </optgroup>
                    <optgroup label="其它可用模型">
                      {otherModels.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.id}
                        </option>
                      ))}
                    </optgroup>
                  </>
                ) : (
                  models.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.id}
                      {m.recommended ? ' · 推荐' : ''}
                    </option>
                  ))
                )}
              </Select>
            )}

            {modelsMsg && <p className="text-[11px] text-slate-500">{modelsMsg}</p>}
          </div>

          <div className="flex flex-wrap items-center gap-2.5 pt-1">
            <Button variant="primary" size="sm" type="submit" disabled={saving || !model.trim()}>
              {saving ? '保存中...' : '保存配置'}
            </Button>
            <Button
              variant="glass"
              size="sm"
              type="button"
              onClick={handleTest}
              disabled={testing || !model.trim()}
            >
              {testing && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              测试所选模型连通性
            </Button>
          </div>
        </form>

        {result && (
          <div
            className={`flex items-start gap-2 text-xs p-3 rounded-xl border ${
              result.ok
                ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                : 'bg-rose-50 border-rose-200 text-rose-700'
            }`}
          >
            {result.ok ? (
              <CheckCircle2 className="w-4 h-4 shrink-0" />
            ) : (
              <XCircle className="w-4 h-4 shrink-0" />
            )}
            <span>{result.message}</span>
          </div>
        )}
    </Card>
  )
}

export function TeacherProfileAndCompliance() {
  const [profSubjects, setProfSubjects] = useState<SubjectType[]>(['math', 'physics', 'chemistry', 'biology'])
  const [profStages, setProfStages] = useState<StageType[]>(['junior', 'senior'])
  const [profBio, setProfBio] = useState('')
  const [profSaving, setProfSaving] = useState(false)
  const [profMsg, setProfMsg] = useState('')

  const [showRanking, setShowRanking] = useState(false)
  const [canEditCompliance, setCanEditCompliance] = useState(false)
  const [compMsg, setCompMsg] = useState('')

  useEffect(() => {
    api
      .getTeacherProfile()
      .then((p) => {
        setProfSubjects(p.subjects)
        setProfStages(p.stages)
        setProfBio(p.bio)
      })
      .catch(() => {})
    api
      .getTenantCompliance()
      .then((c) => {
        setShowRanking(c.show_ranking_to_family)
        setCanEditCompliance(c.can_edit)
      })
      .catch(() => {})
  }, [])

  const saveProfile = async () => {
    if (profSubjects.length === 0 || profStages.length === 0) {
      setProfMsg('请至少选择一个任教科目与一个学段')
      return
    }
    setProfSaving(true)
    setProfMsg('')
    try {
      await api.updateTeacherProfile({ subjects: profSubjects, stages: profStages, bio: profBio })
      setProfMsg('教师任教档案已保存')
    } catch (e) {
      setProfMsg(e instanceof Error ? e.message : '保存失败')
    } finally {
      setProfSaving(false)
    }
  }

  const toggleRanking = async (next: boolean) => {
    setCompMsg('')
    try {
      await api.updateTenantCompliance(next)
      setShowRanking(next)
      setCompMsg(next ? '已允许家庭端查看参考排名' : '已按去焦虑合规原则隐藏家庭端排名（推荐）')
    } catch (e) {
      setCompMsg(e instanceof Error ? e.message : '修改失败')
    }
  }

  return (
    <div className="space-y-4">
      {/* Teacher Teaching Subjects & Stages Profile */}
      <Card className="block p-5 space-y-4">
        <div className="flex items-center gap-2.5">
          <GraduationCap className="w-5 h-5 text-teal-700" />
          <div>
            <h3 className="text-sm font-semibold text-slate-900">教师任教科目与学段档案</h3>
            <p className="text-xs text-slate-500">声明您所教授的理科科目与学段，用于多科家教视图与教研分工</p>
          </div>
        </div>
        <div className="space-y-2">
          <div className="text-xs font-medium text-slate-600">任教科目</div>
          <div className="flex flex-wrap gap-2">
            {ALL_SUBJECTS.map((s) => {
              const active = profSubjects.includes(s)
              return (
                <Pressable
                  key={s}
                  type="button"
                  onClick={() =>
                    setProfSubjects((prev) => (prev.includes(s) ? prev.filter((x) => x !== s) : [...prev, s]))
                  }
                  className={`px-3.5 py-1.5 rounded-full text-xs font-medium border transition-colors ${
                    active
                      ? 'bg-teal-700 text-white border-teal-700 shadow-xs'
                      : 'bg-white/85 text-slate-600 border-slate-200 hover:border-teal-300'
                  }`}
                >
                  {SUBJECT_META[s].label}
                </Pressable>
              )
            })}
          </div>
        </div>
        <div className="space-y-2">
          <div className="text-xs font-medium text-slate-600">任教学段</div>
          <div className="flex flex-wrap gap-2">
            {ALL_STAGES.map((st) => {
              const active = profStages.includes(st)
              return (
                <Pressable
                  key={st}
                  type="button"
                  onClick={() =>
                    setProfStages((prev) =>
                      prev.includes(st) ? prev.filter((x) => x !== st) : [...prev, st],
                    )
                  }
                  className={`px-3.5 py-1.5 rounded-full text-xs font-medium border transition-colors ${
                    active
                      ? 'bg-slate-900 text-white border-slate-900 shadow-xs'
                      : 'bg-white/85 text-slate-600 border-slate-200 hover:border-slate-300'
                  }`}
                >
                  {STAGE_LABELS[st]}
                </Pressable>
              )
            })}
          </div>
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">教学简介（可选）</label>
          <Input
            type="text"
            value={profBio}
            onChange={(e) => setProfBio(e.target.value)}
            placeholder="例如：初高中物理/数学 1 对 1 及中考压轴专题辅导"
            className="w-full text-sm"
          />
        </div>
        <div className="flex items-center gap-3">
          <Button variant="primary" size="sm" type="button" disabled={profSaving} onClick={saveProfile}>
            {profSaving ? '保存中...' : '保存任教档案'}
          </Button>
          {profMsg && <span className="text-xs text-teal-700">{profMsg}</span>}
        </div>
      </Card>

      {/* School / Tenant Compliance Switch */}
      <Card className="block p-5 space-y-3">
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <ShieldCheck className="w-5 h-5 text-emerald-700 shrink-0" />
            <div>
              <h3 className="text-sm font-semibold text-slate-900">去焦虑合规开关：家庭端班级排名展示</h3>
              <p className="text-xs text-slate-500">
                遵循双减与去焦虑理念，默认对家长和学生隐藏绝对班级排名，突出掌握度与具体失分突破口
              </p>
            </div>
          </div>
          <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer shrink-0">
            <Switch
              checked={showRanking}
              disabled={!canEditCompliance}
              onChange={(e) => toggleRanking(e.target.checked)}
            />
            <span>{showRanking ? '已开启' : '默认隐藏'}</span>
          </label>
        </div>
        {compMsg && <div className="text-xs text-emerald-700">{compMsg}</div>}
      </Card>
    </div>
  )
}

export function AISettingsView() {
  const [aiMode, setAiMode] = useState<ExecutionMode>('agent_first')
  const [preferredAgentName, setPreferredAgentName] = useState('Antigravity')

  return (
    <div className="max-w-3xl space-y-5">
      <AgentBridgePanel
        onModeChange={(nextMode, agentName) => {
          setAiMode(nextMode)
          setPreferredAgentName(agentName)
        }}
      />
      <CloudApiSettingsCard aiMode={aiMode} preferredAgentName={preferredAgentName} />
      <TeacherProfileAndCompliance />
    </div>
  )
}
