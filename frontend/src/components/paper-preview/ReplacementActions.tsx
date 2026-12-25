import { Bot, Calculator, RefreshCw, Sparkles } from 'lucide-react'
import type { PaperItem, ReplaceMode } from '../../features/exam-studio/models'
import { Button } from '../ui'

type Props = {
  item: PaperItem
  index: number
  tier?: string
  compact?: boolean
  busy?: boolean
  agentMode?: 'agent_first' | 'agent_only' | 'api_first'
  preferredAgentName?: string
  onRequestAgentVariant?: (index: number) => void
  onReplace?: (index: number, mode: ReplaceMode, tier?: string) => void
  onOpenCandidates?: (index: number, mode: ReplaceMode, tier?: string) => void
}

export function ReplacementActions({
  item,
  index,
  tier,
  compact,
  busy,
  agentMode = 'agent_first',
  preferredAgentName = 'Antigravity',
  onRequestAgentVariant,
  onReplace,
  onOpenCandidates,
}: Props) {
  const local = !item.external_id && !item.open_constraints && item.question_kind !== 'multi_choice'
  const canRenumber = local && !item.is_innovation && !item.provider?.startsWith('ai-') &&
    ['', 'number', 'choice', 'manual', 'multi_blank'].includes(item.kind || '') && /[0-9]/.test(item.stem)
  const canUseAi = local && !item.sub_questions?.length &&
    ['', 'number', 'choice'].includes(item.kind || '') &&
    ['', 'single_choice', 'blank'].includes(item.question_kind || '')
  const shared = { type: 'button', size: 'sm', disabled: busy, className: compact ? 'px-2 py-1 text-[11px] min-h-7' : '' } as const
  const shortAgent = (preferredAgentName || 'Agent').split('（')[0]
  const useAgentFirst = agentMode !== 'api_first' && Boolean(onRequestAgentVariant)
  const triggerSameNode = () => {
    if (onOpenCandidates) onOpenCandidates(index, 'same_node', tier)
    else onReplace?.(index, 'same_node', tier)
  }
  const actions = (
    <>
      <Button {...shared} variant={compact ? 'primary' : 'glass'}
        title="先预览并比较同考点的其他不同问法，再决定是否替换"
        onClick={triggerSameNode}>
        {!compact && <RefreshCw size={13} />}
        {compact ? '换同考点题' : '换同考点题（比较候选）'}
      </Button>
      {canRenumber && (
        <Button {...shared} variant="glass" title="用本地模板保留问法和难度，换一组数据并重算答案与解析"
          onClick={() => onReplace?.(index, 'renumber')}>
          {!compact && <Calculator size={13} />}
          一键改数
        </Button>
      )}
      {canUseAi && useAgentFirst && (
        <Button
          {...shared}
          variant="ai"
          title={`免 API Key：将本题派发给 ${preferredAgentName} 生成全新情境变式，通过本地 SymPy 验算后自动更新`}
          onClick={() => onRequestAgentVariant?.(index)}
        >
          {!compact && <Bot size={13} />}
          {compact ? `请 ${shortAgent} 变式` : `请 ${shortAgent} 变式（免 API）`}
        </Button>
      )}
      {canUseAi && (!useAgentFirst || (!compact && agentMode === 'agent_first')) && (
        <Button
          {...shared}
          variant={useAgentFirst ? 'ghost' : 'ai'}
          title="将题干发给已配置的云端 API Key 模型生成情境变式"
          onClick={() => onReplace?.(index, 'ai_variant', tier)}
        >
          {!compact && <Sparkles size={13} />}
          {useAgentFirst ? '传统 API Key 直连变式（兜底）' : 'AI 智能变式'}
        </Button>
      )}
    </>
  )
  if (compact) return actions
  return (
    <div className="grid grid-cols-1 gap-1.5">
      {actions}
      <p className="text-[11px] leading-relaxed text-slate-500">
        换题保留考点，改变问法。{canRenumber && '改数保留原问法和难度，可离线使用。'}
        {canUseAi && (useAgentFirst ? `默认由 ${shortAgent} 免 API 变式并通过本地验算。` : 'AI 会根据原题设计新情境。')}
      </p>
    </div>
  )
}
