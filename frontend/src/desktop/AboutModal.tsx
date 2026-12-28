import { useEffect, useState } from 'react'
import { SponsorMilkTeaContent } from '../components/SponsorMilkTeaModal'
import { Button, Modal, SegmentedControl } from '../components/ui'
import { DesktopUpdaterCard, type UpdateCheckInfo } from './DesktopUpdaterCard'

export interface BuildInfoData {
  product_name: string
  product_version: string
  build_id: string
  git_rev: string
  git_dirty: boolean
  built_at: string
  schema_version: number
  question_bank_version: string
  question_bank_packs: number
  runtime_mode: 'desktop' | 'web'
  features: {
    desktopCommands: boolean
    workspaceTabs: boolean
    taskCenter: boolean
    presentationWindow: boolean
  }
}

const SHORTCUTS = [
  { keys: 'Ctrl + B', desc: '平滑收起 / 展开左侧导航边栏' },
  { keys: 'Ctrl + K', desc: '打开全局命令面板，快速跳转或执行操作' },
  { keys: 'Ctrl + N', desc: '新建一份空白仅出卷草稿' },
  { keys: 'Ctrl + O', desc: '打开最近文档与可恢复草稿列表' },
  { keys: 'Ctrl + S', desc: '保存当前试卷、模板版本或暂存阅卷进度' },
  { keys: 'Ctrl + P', desc: '打开当前试卷的印前检查与规范导出面板' },
  { keys: 'Ctrl + Z / Y', desc: '撤销 / 重做草稿中的改分、换题与调序（最多 30 步）' },
  { keys: 'Ctrl + Tab', desc: '切换至下一个打开的工作标签' },
  { keys: 'Ctrl + W', desc: '关闭当前工作标签（自动检查未保存内容）' },
  { keys: '← / → / PgUp / PgDn', desc: '在印前真页与试卷翻页台快速翻页' },
  { keys: '0–9 / Enter', desc: '同题复核中快速录分并暂存跳转到下一份' },
  { keys: 'Esc', desc: '依次关闭最上层弹窗、命令面板或讲解模式' },
  { keys: 'Alt + F4', desc: '触发桌面安全退出保护（检查所有未保存修改）' },
]

export type AboutModalTab = 'about' | 'shortcuts' | 'sponsor'

interface Props {
  open: boolean
  initialTab?: AboutModalTab
  onClose: () => void
  buildInfo: BuildInfoData | null
  canUpdate?: boolean
  onUpdateFound?: (info: UpdateCheckInfo) => void
}

export function AboutModal({ open, initialTab = 'about', onClose, buildInfo, canUpdate = true, onUpdateFound }: Props) {
  const [tab, setTab] = useState<AboutModalTab>(initialTab)

  useEffect(() => {
    if (open) setTab(initialTab)
  }, [open, initialTab])

  const modalTitle =
    tab === 'about' ? '关于理析学情' : tab === 'shortcuts' ? '键盘快捷键速查' : '请开发者喝奶茶'

  return (
    <Modal open={open} onClose={onClose} title={modalTitle} width="max-w-lg">
      <div className="space-y-4">
        <SegmentedControl<AboutModalTab>
          label="帮助页面"
          value={tab}
          change={setTab}
          options={[
            { value: 'about', label: '版本信息' },
            { value: 'shortcuts', label: '快捷键' },
            { value: 'sponsor', label: '请喝奶茶' },
          ]}
        />

        {tab === 'about' ? (
          <div className="space-y-3">
            <div className="rounded-2xl border border-slate-200/90 bg-slate-50/70 p-4 space-y-2 text-sm">
              <div className="flex justify-between gap-4">
                <span className="text-slate-500">产品名称</span>
                <span className="font-semibold text-slate-900">{buildInfo?.product_name || '理析学情'}</span>
              </div>
              <div className="flex justify-between gap-4">
                <span className="text-slate-500">产品版本</span>
                <span className="font-mono font-semibold text-teal-800">v{buildInfo?.product_version || '1.1.4'}</span>
              </div>
              <div className="flex justify-between gap-4">
                <span className="text-slate-500">构建编号</span>
                <span className="font-mono text-slate-800">{buildInfo?.build_id || 'dev-local'}</span>
              </div>
              <div className="flex justify-between gap-4">
                <span className="text-slate-500">源码修订</span>
                <span className="font-mono text-slate-800">
                  {buildInfo?.git_rev || 'unknown'}
                  {buildInfo?.git_dirty ? ' (含本地修改)' : ''}
                </span>
              </div>
              <div className="flex justify-between gap-4">
                <span className="text-slate-500">构建时间</span>
                <span className="font-mono text-xs text-slate-700">{buildInfo?.built_at || '—'}</span>
              </div>
              <div className="flex justify-between gap-4">
                <span className="text-slate-500">数据结构版本</span>
                <span className="font-mono text-slate-800">Schema v{buildInfo?.schema_version ?? 2}</span>
              </div>
              <div className="flex justify-between gap-4">
                <span className="text-slate-500">离线题包版本</span>
                <span className="font-mono text-xs text-slate-800">
                  {buildInfo?.question_bank_version || '—'}（{buildInfo?.question_bank_packs ?? 0} 包）
                </span>
              </div>
              <div className="flex justify-between gap-4">
                <span className="text-slate-500">运行形态</span>
                <span className="font-medium text-slate-800">
                  {buildInfo?.runtime_mode === 'desktop' ? 'Windows 本机桌面工作台' : '浏览器模式'}
                </span>
              </div>
            </div>
            <DesktopUpdaterCard compact canInstall={canUpdate} onUpdateFound={onUpdateFound} />
            <p className="text-xs text-slate-500 leading-5">
              本地数据优先存储于本机受控目录。外联多模态视觉识别或 AI 命题仅在您主动发起时调用所选供应商。
            </p>
          </div>
        ) : tab === 'shortcuts' ? (
          <div className="divide-y divide-slate-100 rounded-2xl border border-slate-200/90 bg-white max-h-80 overflow-y-auto">
            {SHORTCUTS.map((s) => (
              <div key={s.keys} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
                <span className="text-slate-700">{s.desc}</span>
                <kbd className="shrink-0 text-[11px] font-mono px-2.5 py-0.5 rounded-full border border-slate-200 bg-slate-50 text-slate-700">
                  {s.keys}
                </kbd>
              </div>
            ))}
          </div>
        ) : (
          <SponsorMilkTeaContent />
        )}

        <div className="flex justify-end">
          <Button variant="primary" size="sm" onClick={onClose}>
            知道了
          </Button>
        </div>
      </div>
    </Modal>
  )
}
