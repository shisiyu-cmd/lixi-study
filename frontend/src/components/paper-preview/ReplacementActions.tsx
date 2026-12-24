import { Calculator, RefreshCw, Sparkles } from 'lucide-react'
import type { PaperItem, ReplaceMode } from '../../features/exam-studio/models'
import { Button } from '../ui'

type Props = {
  item: PaperItem
  index: number
  tier?: string
  compact?: boolean
  busy?: boolean
  onReplace?: (index: number, mode: ReplaceMode, tier?: string) => void
}

export function ReplacementActions({ item, index, tier, compact, busy, onReplace }: Props) {
  const local = !item.external_id && !item.open_constraints && item.question_kind !== 'multi_choice'
  const canRenumber = local && !item.is_innovation && !item.provider?.startsWith('ai-') &&
    ['', 'number', 'choice', 'manual', 'multi_blank'].includes(item.kind || '') && /[0-9]/.test(item.stem)
  const canUseAi = local && !item.sub_questions?.length &&
    ['', 'number', 'choice'].includes(item.kind || '') &&
    ['', 'single_choice', 'blank'].includes(item.question_kind || '')
  const shared = { type: 'button', size: 'sm', disabled: busy, className: compact ? 'px-2 py-1 text-[11px] min-h-7' : '' } as const
  const actions = (
    <>
      <Button {...shared} variant={compact ? 'primary' : 'glass'}
        title="保留知识点、题型和分值，从题库换一道不同问法的题"
        onClick={() => onReplace?.(index, 'same_node', tier)}>
        {!compact && <RefreshCw size={13} />}
        {compact ? '换同考点题' : '换一道同考点新题'}
      </Button>
      {canRenumber && (
        <Button {...shared} variant="glass" title="用本地模板保留问法和难度，换一组数据并重算答案与解析"
          onClick={() => onReplace?.(index, 'renumber')}>
          {!compact && <Calculator size={13} />}
          一键改数
        </Button>
      )}
      {canUseAi && (
        <Button {...shared} variant="ai" title="将题干发给已配置的 AI，改变情境或推理方式，验算通过后替换"
          onClick={() => onReplace?.(index, 'ai_variant', tier)}>
          {!compact && <Sparkles size={13} />}
          AI 智能变式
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
        {canUseAi && 'AI 会根据原题设计新情境。'}
      </p>
    </div>
  )
}
