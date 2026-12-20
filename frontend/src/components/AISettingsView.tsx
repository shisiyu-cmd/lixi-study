import { CheckCircle2, Cpu, GraduationCap, Loader2, ScanLine, ShieldCheck, XCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { STAGE_LABELS, SUBJECT_META, type StageType, type SubjectType } from '../types'
import { Button, Card, Input, Pressable } from './ui'

const ALL_SUBJECTS: SubjectType[] = ['math', 'physics', 'chemistry', 'biology']
const ALL_STAGES: StageType[] = ['junior', 'senior']

export function AISettingsView() {
  const [usage, setUsage] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [model, setModel] = useState('')
  const [hasKey, setHasKey] = useState(false)
  const [localOcr, setLocalOcr] = useState<{
    configured: boolean
    provider: string
    endpoint: string | null
  } | null>(null)
  const [testing, setTesting] = useState(false)
  const [saving, setSaving] = useState(false)
  const [result, setResult] = useState<{ ok: boolean; message: string } | null>(null)

  // Teacher subject profile
  const [profSubjects, setProfSubjects] = useState<SubjectType[]>(['math', 'physics', 'chemistry', 'biology'])
  const [profStages, setProfStages] = useState<StageType[]>(['junior', 'senior'])
  const [profBio, setProfBio] = useState('')
  const [profSaving, setProfSaving] = useState(false)
  const [profMsg, setProfMsg] = useState('')

  // Tenant compliance toggle (ranking visibility)
  const [showRanking, setShowRanking] = useState(false)
  const [canEditCompliance, setCanEditCompliance] = useState(false)
  const [compMsg, setCompMsg] = useState('')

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
      setBaseUrl(data.effective_base_url)
      setModel(data.effective_model)
      setLocalOcr(data.local_ocr || null)
    })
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

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    setResult(null)
    try {
      await api.updateAISettings({ vision_base_url: baseUrl, vision_model: model })
      setResult({ ok: true, message: '工作空间视觉模型配置已保存' })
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
      const res = await api.testVision()
      setResult({ ok: res.ok, message: res.message })
    } catch (err) {
      setResult({ ok: false, message: err instanceof Error ? err.message : '测试失败' })
    } finally {
      setTesting(false)
    }
  }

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
    <div className="max-w-3xl space-y-5">
      <Card className="block p-6 space-y-5">
        <div className="flex items-center gap-2.5">
          <Cpu className="w-5 h-5 text-slate-700" />
          <div>
            <h2 className="text-base font-semibold text-slate-900">可插拔多模态视觉模型与本地 OCR 双通道</h2>
            <p className="text-xs text-slate-500">
              支持阿里云百炼 (Qwen-VL)、智谱 GLM-4V、Gemini 及学校私有化 vLLM；可挂载本地 PaddleOCR / Pix2Text
              / MinerU 双通道
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
          <div className="px-3 py-2.5 rounded-lg bg-slate-50 border border-slate-200 flex items-center justify-between gap-2">
            <span className="text-slate-600">服务端 VLM API Key</span>
            <span className={hasKey ? 'text-emerald-700 font-semibold' : 'text-sky-700 font-semibold'}>
              {hasKey ? '已安全配置' : '未配置'}
            </span>
          </div>
          <div className="px-3 py-2.5 rounded-lg bg-slate-50 border border-slate-200 flex items-center justify-between gap-2">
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
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">OpenAI 兼容 Base URL</label>
            <Input
              type="text"
              value={baseUrl}
              readOnly
              title="请在后端环境变量中设置服务地址"
              className="w-full text-sm font-mono"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">视觉模型 ID</label>
            <Input
              type="text"
              value={model}
              onChange={(e) => setModel(e.target.value)}
              className="w-full text-sm font-mono"
            />
            <p className="text-[11px] text-slate-400 mt-1">服务地址由后端配置，测试连通性会调用所选模型。</p>
          </div>

          <div className="flex items-center gap-2.5">
            <Button variant="primary" size="sm" type="submit" disabled={saving}>
              {saving ? '保存中...' : '保存配置'}
            </Button>
            <Button variant="secondary" size="sm" type="button" onClick={handleTest} disabled={testing}>
              {testing && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              测试模型连通性
            </Button>
          </div>
        </form>

        {result && (
          <div
            className={`flex items-start gap-2 text-xs p-3 rounded-lg border ${
              result.ok
                ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                : 'bg-red-50 border-red-200 text-red-700'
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

      {/* Teacher Teaching Subjects & Stages Profile */}
      <Card className="block p-6 space-y-4">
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
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                    active
                      ? 'bg-teal-700 text-white border-teal-700'
                      : 'bg-white text-slate-600 border-slate-200'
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
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                    active
                      ? 'bg-slate-900 text-white border-slate-900'
                      : 'bg-white text-slate-600 border-slate-200'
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
      <Card className="block p-6 space-y-3">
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
            <Input
              type="checkbox"
              checked={showRanking}
              disabled={!canEditCompliance}
              onChange={(e) => toggleRanking(e.target.checked)}
              className="w-4 h-4 accent-teal-700"
            />
            {showRanking ? '已开启' : '默认隐藏'}
          </label>
        </div>
        {compMsg && <div className="text-xs text-emerald-700">{compMsg}</div>}
      </Card>
    </div>
  )
}
