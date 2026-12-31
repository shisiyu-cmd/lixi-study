import {
  Activity,
  Bot,
  Cpu,
  HardDrive,
  Lock,
  LogOut,
  Smartphone,
  UserRound,
} from 'lucide-react'
import { useEffect, useState, type ComponentType } from 'react'
import { AgentBridgePanel, type ExecutionMode } from '../../components/AgentBridgePanel'
import { CloudApiSettingsCard, TeacherProfileAndCompliance } from '../../components/AISettingsView'
import { SponsorMilkTeaCard } from '../../components/SponsorMilkTeaModal'
import { Button, Card } from '../../components/ui'
import { DataMaintenancePanel } from '../../desktop/DataMaintenancePanel'
import { DesktopUpdaterCard } from '../../desktop/DesktopUpdaterCard'
import { api } from '../../lib/api'
import { AccountCenter } from '../account/AccountCenter'
import { SchoolAccess } from '../shared/SchoolAccess'

export type SettingsSection = 'account' | 'ai' | 'diagnostics' | 'system'

interface SettingsWorkbenchProps {
  section: SettingsSection
  onSectionChange: (next: SettingsSection) => void
  admin: boolean
  user: { full_name: string; account?: string | null; phone_or_email?: string | null }
  spaceName: string
  onLogout: () => void
  onSwitchToParentPreview: () => void
  onOpenSponsor: () => void
  onUpdateFound: (upd: { ok: boolean; has_update: boolean; latest_version: string | null }) => void
}

interface NavGroup {
  group: string
  items: {
    id: SettingsSection
    label: string
    hint: string
    icon: ComponentType<{ className?: string }>
    adminOnly?: boolean
  }[]
}

const NAV_GROUPS: NavGroup[] = [
  {
    group: '账号与教学',
    items: [
      {
        id: 'account',
        label: '账号与空间',
        hint: '个人档案、合规与多端',
        icon: UserRound,
      },
    ],
  },
  {
    group: 'AI 能力与联调',
    items: [
      {
        id: 'ai',
        label: 'AI 与 Agent',
        hint: 'Agent 路由、托管与 API',
        icon: Bot,
        adminOnly: true,
      },
      {
        id: 'diagnostics',
        label: '运行日志与自检',
        hint: '系统体检与实时日志',
        icon: Activity,
        adminOnly: true,
      },
    ],
  },
  {
    group: '系统与维护',
    items: [
      {
        id: 'system',
        label: '数据与更新',
        hint: '备份恢复、更新与支持',
        icon: HardDrive,
      },
    ],
  },
]

const SECTION_META: Record<SettingsSection, { title: string; subtitle: string; icon: ComponentType<{ className?: string }> }> = {
  account: {
    title: '账号与教学空间',
    subtitle: '管理当前教师身份、任教科目与学段档案、家庭端合规及手机共用入口',
    icon: UserRound,
  },
  ai: {
    title: 'AI 与 Agent 接入',
    subtitle: '统一管理主力 Agent 路由、桌面托管自动接单，以及可选的传统云端 API / 本地 OCR 兜底通道',
    icon: Bot,
  },
  diagnostics: {
    title: '运行日志与一键自检',
    subtitle: '查看脱敏运行日志流、快速定位 Agent 联调与服务异常，支持一键导出诊断摘要',
    icon: Activity,
  },
  system: {
    title: '数据维护与软件更新',
    subtitle: '管理当前教学空间的备份恢复、检查桌面版流式更新以及支持开发者',
    icon: HardDrive,
  },
}

export function SettingsWorkbench({
  section,
  onSectionChange,
  admin,
  user,
  spaceName,
  onLogout,
  onSwitchToParentPreview,
  onOpenSponsor,
  onUpdateFound,
}: SettingsWorkbenchProps) {
  const [aiSubTab, setAiSubTab] = useState<'agent' | 'api'>('agent')
  const [aiMode, setAiMode] = useState<ExecutionMode>('agent_first')
  const [preferredAgentName, setPreferredAgentName] = useState('Antigravity')

  // Sync current AI execution mode badge when entering API sub-tab (Agent sub-tab syncs via onModeChange)
  useEffect(() => {
    if (!admin || section !== 'ai' || aiSubTab !== 'api') return
    api
      .getAgentBridgeConfig()
      .then((cfg) => {
        setAiMode(cfg.ai_execution_mode)
        setPreferredAgentName(cfg.preferred_agent_name || 'Antigravity')
      })
      .catch(() => {})
  }, [admin, section, aiSubTab])

  const allItems = NAV_GROUPS.flatMap((g) => g.items)
  const meta = SECTION_META[section]
  const HeaderIcon = meta.icon
  const accountLabel = user.account || user.phone_or_email || ''

  return (
    <div className="flex flex-col md:flex-row h-full min-h-0 bg-white">
      {/* Left Desktop Category Rail */}
      <aside
        aria-label="设置分类导航"
        className="hidden md:flex md:flex-col w-56 shrink-0 border-r border-[#e2e8f0] bg-[#f8fafc] px-3 py-4 overflow-y-auto"
      >
        <div className="px-2 pb-3 mb-2 border-b border-slate-200/80">
          <div className="text-xs font-semibold text-slate-900">设置中心</div>
          <div className="text-[11px] text-slate-500 mt-0.5 truncate" title={spaceName}>
            {spaceName || '当前教学空间'}
          </div>
        </div>

        <nav className="space-y-4">
          {NAV_GROUPS.map((grp) => (
            <div key={grp.group} className="space-y-1">
              <div className="px-2 text-[10.5px] font-semibold tracking-wider text-slate-400">
                {grp.group}
              </div>
              {grp.items.map((item) => {
                const Icon = item.icon
                const active = section === item.id
                const locked = Boolean(item.adminOnly && !admin)
                return (
                  <button
                    key={item.id}
                    type="button"
                    aria-current={active ? 'page' : undefined}
                    onClick={() => onSectionChange(item.id)}
                    className={`w-full text-left flex items-start gap-2.5 px-2.5 py-2 rounded-lg border transition-colors ${
                      active
                        ? 'bg-teal-50/90 text-teal-900 border-teal-200 shadow-2xs'
                        : 'bg-transparent text-slate-700 border-transparent hover:bg-slate-200/50 hover:text-slate-900'
                    }`}
                  >
                    <Icon
                      className={`w-4 h-4 mt-0.5 shrink-0 ${
                        active ? 'text-teal-700' : 'text-slate-500'
                      }`}
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-1">
                        <span className="text-[13px] font-medium leading-tight truncate">
                          {item.label}
                        </span>
                        {locked && <Lock className="w-3 h-3 text-slate-400 shrink-0" />}
                      </div>
                      <div
                        className={`text-[11px] leading-snug mt-0.5 truncate ${
                          active ? 'text-teal-700/80' : 'text-slate-400'
                        }`}
                      >
                        {item.hint}
                      </div>
                    </div>
                  </button>
                )
              })}
            </div>
          ))}
        </nav>
      </aside>

      {/* Mobile / Narrow Horizontal Category Bar */}
      <div className="md:hidden shrink-0 border-b border-[#e2e8f0] bg-[#f8fafc] px-3 py-2 overflow-x-auto">
        <div className="flex items-center gap-1.5 min-w-max">
          {allItems.map((item) => {
            const Icon = item.icon
            const active = section === item.id
            return (
              <button
                key={item.id}
                type="button"
                aria-current={active ? 'page' : undefined}
                onClick={() => onSectionChange(item.id)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                  active
                    ? 'bg-teal-700 text-white border-teal-700'
                    : 'bg-white text-slate-600 border-slate-200 hover:border-slate-300'
                }`}
              >
                <Icon className="w-3.5 h-3.5 shrink-0" />
                <span>{item.label}</span>
              </button>
            )
          })}
        </div>
      </div>

      {/* Right Focused Content Pane */}
      <div className="flex-1 min-w-0 overflow-y-auto bg-[#f8fafc]/50 px-5 md:px-8 py-5">
        <div className="max-w-4xl space-y-5">
          {/* Category Header */}
          <div className="flex flex-wrap items-start justify-between gap-3 pb-3.5 border-b border-slate-200/90">
            <div className="flex items-start gap-2.5 min-w-0">
              <div className="w-8 h-8 rounded-lg bg-slate-900 text-white flex items-center justify-center shrink-0 mt-0.5">
                <HeaderIcon className="w-4 h-4" />
              </div>
              <div className="min-w-0">
                <h2 className="text-base font-semibold text-slate-900 leading-snug">{meta.title}</h2>
                <p className="text-xs text-slate-500 mt-0.5">{meta.subtitle}</p>
              </div>
            </div>

            {section === 'ai' && admin && (
              <div
                role="tablist"
                aria-label="AI 通道分类"
                className="inline-flex items-center rounded-lg bg-slate-200/75 p-0.5 border border-slate-200"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={aiSubTab === 'agent'}
                  onClick={() => setAiSubTab('agent')}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${
                    aiSubTab === 'agent'
                      ? 'bg-white text-teal-900 shadow-2xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  <Bot className="w-3.5 h-3.5" />
                  <span>Agent 接入（主力）</span>
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={aiSubTab === 'api'}
                  onClick={() => setAiSubTab('api')}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${
                    aiSubTab === 'api'
                      ? 'bg-white text-slate-900 shadow-2xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  <Cpu className="w-3.5 h-3.5" />
                  <span>传统 API 与 OCR（兜底）</span>
                </button>
              </div>
            )}
          </div>

          {/* 1. Account & Workspace */}
          {section === 'account' && (
            <div className="space-y-4">
              <Card className="block p-5">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="w-11 h-11 rounded-xl bg-teal-700 text-white font-semibold text-base flex items-center justify-center shrink-0">
                      {(user.full_name || '师').slice(0, 1)}
                    </div>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold text-slate-900 truncate">
                          {user.full_name}
                        </span>
                        <span className="inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium bg-teal-50 text-teal-800 border border-teal-200">
                          {admin ? '空间管理员' : '任课教师'}
                        </span>
                      </div>
                      <div className="text-xs text-slate-500 mt-0.5 truncate">
                        {accountLabel ? `${accountLabel} · ` : ''}
                        当前教学空间：{spaceName || '默认空间'}
                      </div>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Button variant="secondary" size="sm" type="button" onClick={onSwitchToParentPreview}>
                      <Smartphone className="w-3.5 h-3.5" />
                      切换至家长端视角
                    </Button>
                    <Button variant="ghost" size="sm" type="button" onClick={onLogout}>
                      <LogOut className="w-3.5 h-3.5" />
                      退出登录
                    </Button>
                  </div>
                </div>
              </Card>

              <TeacherProfileAndCompliance />
              <SchoolAccess />
              <AccountCenter admin={admin} logout={onLogout} />
            </div>
          )}

          {/* 2. AI & Agent */}
          {section === 'ai' && (
            admin ? (
              <div className="space-y-4">
                {aiSubTab === 'agent' ? (
                  <AgentBridgePanel
                    key="agent"
                    section="agent"
                    onModeChange={(nextMode, agentName) => {
                      setAiMode(nextMode)
                      setPreferredAgentName(agentName)
                    }}
                  />
                ) : (
                  <CloudApiSettingsCard aiMode={aiMode} preferredAgentName={preferredAgentName} />
                )}
              </div>
            ) : (
              <Card className="block p-6 space-y-3">
                <div className="flex items-center gap-2 text-slate-900 font-semibold text-sm">
                  <Lock className="w-4 h-4 text-slate-500" />
                  仅空间管理员可配置 AI 与 Agent 接入
                </div>
                <p className="text-xs text-slate-600 leading-relaxed">
                  当前账号在「{spaceName}」为任课教师身份。如需切换默认 Agent、签发桥接令牌或调整云端模型供应商，请联系空间管理员操作。
                </p>
                <div>
                  <Button variant="secondary" size="sm" type="button" onClick={() => onSectionChange('account')}>
                    返回账号与空间
                  </Button>
                </div>
              </Card>
            )
          )}

          {/* 3. Diagnostics & Live Logs */}
          {section === 'diagnostics' && (
            admin ? (
              <AgentBridgePanel key="diagnostics" section="diagnostics" />
            ) : (
              <Card className="block p-6 space-y-3">
                <div className="flex items-center gap-2 text-slate-900 font-semibold text-sm">
                  <Lock className="w-4 h-4 text-slate-500" />
                  仅空间管理员可查看运行日志与系统自检
                </div>
                <p className="text-xs text-slate-600 leading-relaxed">
                  运行日志与服务自检包含教学空间级的接口诊断信息，默认仅向空间管理员开放。
                </p>
                <div>
                  <Button variant="secondary" size="sm" type="button" onClick={() => onSectionChange('account')}>
                    返回账号与空间
                  </Button>
                </div>
              </Card>
            )
          )}

          {/* 4. Data Maintenance & App Updates */}
          {section === 'system' && (
            <div className="space-y-4">
              <DataMaintenancePanel admin={admin} />
              <DesktopUpdaterCard canInstall={admin} onUpdateFound={onUpdateFound} />
              <SponsorMilkTeaCard onOpen={onOpenSponsor} />
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
