import type { Paper, PaperItem } from './models'

export const layouts = [
  { value: 'a4_single', label: 'A4 单栏' },
  { value: 'a4_double', label: 'A4 双栏' },
  { value: 'a3_double', label: 'A3 双栏' },
] as const
export type Layout = (typeof layouts)[number]['value']
export type Kind = 'student' | 'key' | 'sheet'
export type FigureTier = 'compact' | 'standard' | 'detailed'
export const layoutOptions = [...layouts]

const COMPACT_FIGURE_TYPES = new Set([
  'triangle',
  'circle_line',
  'circle_tangent',
  'inverse_k',
  'parabola',
  'parabola_conic',
  'pendulum',
  'block_pull',
  'organic_skeletal',
  'buoyancy',
  'ecosystem_pyramid',
  'vt_graph',
])

const DETAILED_FIGURE_TYPES = new Set([
  'vernier_caliper',
  'micrometer',
  'multimeter',
  'gas_apparatus',
  'electrochem',
  'pedigree',
  'cell_division',
  'reflex_arc',
  'magnetic_field',
  'em_induction',
  'blocks_connected',
])

const DETAILED_CAPTION_HINTS = [
  '游标卡尺',
  '螺旋测微器',
  '多用电表',
  '表盘',
  '系谱',
  '反射弧',
  '原电池',
  '电解池',
  '离子交换膜',
  '制取',
  '装置',
  '复合场',
  '速度选择器',
  '导轨',
  '分裂',
  '连接体',
  '板块叠放',
]

const COMPACT_CAPTION_HINTS = [
  '键线式',
  '单摆',
  '切线',
  '反比例',
  '金字塔',
  'v-t',
  '圆心到直线',
  '直角三角形',
]

export function classifyFigureTier(
  item: Pick<PaperItem, 'figure_spec' | 'figure_svg' | 'figure_caption'>,
): FigureTier {
  const explicit = item.figure_spec?.size || item.figure_spec?.tier
  if (explicit === 'compact' || explicit === 'standard' || explicit === 'detailed') {
    return explicit
  }
  const markup = item.figure_svg || ''
  const cap = item.figure_caption || ''

  if (/<image\b/i.test(markup)) {
    const mw = markup.match(/\bwidth=["'](\d+(?:\.\d+)?)/i)
    const mh = markup.match(/\bheight=["'](\d+(?:\.\d+)?)/i)
    const w = mw ? Number(mw[1]) : 360
    const h = mh ? Number(mh[1]) : 220
    if (w >= 420 || (h > 0 && w / h >= 1.9)) return 'detailed'
    if (w <= 250) return 'compact'
    return 'standard'
  }

  const nTexts = (markup.match(/<text\b/gi) || []).length
  const nShapes = (markup.match(/<(?:line|path|circle|rect|polygon|ellipse|polyline)\b/gi) || []).length
  const figType = item.figure_spec?.type || ''

  if (DETAILED_FIGURE_TYPES.has(figType)) return 'detailed'
  if (COMPACT_FIGURE_TYPES.has(figType)) {
    return nTexts >= 15 || nShapes >= 34 ? 'standard' : 'compact'
  }
  if (figType) {
    if (nTexts >= 14 || nShapes >= 36 || DETAILED_CAPTION_HINTS.some((k) => cap.includes(k))) {
      return 'detailed'
    }
    return 'standard'
  }

  if (DETAILED_CAPTION_HINTS.some((k) => cap.includes(k)) || nTexts >= 14 || nShapes >= 34) {
    return 'detailed'
  }
  if (COMPACT_CAPTION_HINTS.some((k) => cap.includes(k)) || (nTexts <= 7 && nShapes <= 14)) {
    return 'compact'
  }
  return 'standard'
}

export function figureWidthPx(
  item: Pick<PaperItem, 'figure_spec' | 'figure_svg' | 'figure_caption'>,
  layout: Layout,
): number {
  const tier = classifyFigureTier(item)
  const colW = paperSpec(layout).columnWidth
  const pct =
    layout === 'a4_double'
      ? { compact: 0.64, standard: 0.8, detailed: 0.95 }[tier]
      : { compact: 0.38, standard: 0.5, detailed: 0.68 }[tier]
  const target = Math.round(colW * pct)
  const markup = item.figure_svg || ''
  if (/<image\b/i.test(markup)) {
    const mw = markup.match(/\bwidth=["'](\d+(?:\.\d+)?)/i)
    const natW = mw ? Number(mw[1]) : 0
    if (natW > 0) return Math.min(target, Math.max(180, Math.round(natW * 1.35)))
  }
  return target
}

export function paperPath(p: Paper) {
  return (p.mode === 'draft' ? '/paper-drafts/' : '/papers/') + p.id
}

export function paperSpec(layout: Layout) {
  const wide = layout === 'a3_double'
  const columns = layout === 'a4_single' ? 1 : 2
  const width = wide ? 1587 : 794
  const height = 1123
  const top = wide ? 54 : 68
  const left = wide ? 98 : 100
  const gap = wide ? 68 : 34
  const bodyWidth = width - left - (wide ? 54 : 68)
  return {
    name: wide ? 'A3' : 'A4',
    wide,
    columns,
    width,
    height,
    top,
    left,
    gap,
    bodyWidth,
    columnWidth: (bodyWidth - (columns - 1) * gap) / columns,
    columnHeight: height - top - (wide ? 60 : 72),
    dimensions: wide ? '420×297mm' : '210×297mm',
  }
}

export function face(index: number, wide: boolean) {
  return {
    label: '第 ' + (Math.floor(index / 2) + 1) + ' 张 · ' + (index % 2 ? '背面' : '正面'),
    sub_pages: wide ? [2 * index + 1, 2 * index + 2] : [index + 1],
  }
}
