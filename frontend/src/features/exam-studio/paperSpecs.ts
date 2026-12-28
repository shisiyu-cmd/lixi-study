import type { Paper, PaperItem } from './models'

export const layouts = [
  { value: 'a4_single', label: 'A4 单栏' },
  { value: 'a4_double', label: 'A4 双栏' },
  { value: 'a3_double', label: 'A3 双栏' },
] as const
export type Layout = (typeof layouts)[number]['value']
export const spacings = [
  { value: 'writing', label: '留白作答' },
  { value: 'compact', label: '省纸紧凑' },
] as const
export type SpacingMode = (typeof spacings)[number]['value']
export type Kind = 'student' | 'key' | 'sheet'
export type FigureTier = 'compact' | 'standard' | 'detailed'
export const layoutOptions = [...layouts]
export const spacingOptions = [...spacings]

const COMPACT_FIGURE_TYPES = new Set([
  'triangle',
  'circle_line',
  'circle_tangent',
  'inverse_k',
  'parabola',
  'parabola_conic',
  'ellipse_conic',
  'solid_coords',
  'solid_geometry',
  'pendulum',
  'block_pull',
  'circular_motion',
  'projectile',
  'refraction',
  'organic_skeletal',
  'buoyancy',
  'ecosystem_pyramid',
  'population_curve',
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
  '椭圆',
  '正方体',
  '长方体',
  '建系',
  '立体几何',
  '平抛',
  '圆周运动',
  '折射',
  '种群',
]

function svgAspectRatio(markup: string): number {
  const mv = markup.match(
    /\bviewBox=["']\s*[+-]?\d+(?:\.\d+)?[\s,]+[+-]?\d+(?:\.\d+)?[\s,]+(\d+(?:\.\d+)?)[\s,]+(\d+(?:\.\d+)?)\s*["']/i,
  )
  if (mv) {
    const w = Number(mv[1])
    const h = Number(mv[2])
    if (w > 0 && h > 0) return Math.max(0.55, Math.min(3.2, w / h))
  }
  const mw = markup.match(/\bwidth=["'](\d+(?:\.\d+)?)/i)
  const mh = markup.match(/\bheight=["'](\d+(?:\.\d+)?)/i)
  if (mw && mh) {
    const w = Number(mw[1])
    const h = Number(mh[1])
    if (w > 0 && h > 0) return Math.max(0.55, Math.min(3.2, w / h))
  }
  return 340 / 190
}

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
    if (w <= 260) return 'compact'
    return 'standard'
  }

  const nTexts = (markup.match(/<text\b/gi) || []).length
  const nShapes = (markup.match(/<(?:line|path|circle|rect|polygon|ellipse|polyline)\b/gi) || []).length
  const figType = item.figure_spec?.type || ''

  if (DETAILED_FIGURE_TYPES.has(figType)) return 'detailed'
  if (COMPACT_FIGURE_TYPES.has(figType)) {
    return nTexts >= 16 || nShapes >= 36 ? 'standard' : 'compact'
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
  density: 0 | 1 | 2 | 3 = 0,
  spacing: SpacingMode = 'writing',
): number {
  const tier = classifyFigureTier(item)
  const colW = paperSpec(layout).columnWidth
  const baseSpacingScale = spacing === 'compact' ? 0.88 : 1.0
  const densityScale = (layout === 'a3_double' ? [0.96, 0.86, 0.78, 0.72][density] : 1) * baseSpacingScale
  const pct =
    layout === 'a4_double'
      ? { compact: 0.54, standard: 0.68, detailed: 0.86 }[tier]
      : layout === 'a3_double'
        ? { compact: 0.26, standard: 0.35, detailed: 0.5 }[tier]
        : { compact: 0.28, standard: 0.38, detailed: 0.54 }[tier]
  const markup = item.figure_svg || ''
  const maxHeightPx =
    (layout === 'a4_double'
      ? { compact: 98, standard: 132, detailed: 181 }[tier]
      : { compact: 113, standard: 158, detailed: 212 }[tier]) * densityScale
  const aspect = svgAspectRatio(markup)
  const floorPx = layout === 'a4_double' ? 112 : Math.round(126 * densityScale)
  const heightCapped = Math.round(maxHeightPx * aspect)
  const target = Math.max(floorPx, Math.min(Math.round(colW * pct * densityScale), heightCapped))
  if (/<image\b/i.test(markup)) {
    const mw = markup.match(/\bwidth=["'](\d+(?:\.\d+)?)/i)
    const natW = mw ? Number(mw[1]) : 0
    if (natW > 0) return Math.min(target, Math.max(120, Math.round(natW * 1.25 * densityScale)))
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
  const top = wide ? 44 : 68
  const left = wide ? 88 : 100
  const gap = wide ? 50 : 34
  const bodyWidth = width - left - (wide ? 44 : 68)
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
    columnHeight: height - top - (wide ? 50 : 72),
    dimensions: wide ? '420×297mm' : '210×297mm',
  }
}

export function face(index: number, wide: boolean) {
  return {
    label: '第 ' + (Math.floor(index / 2) + 1) + ' 张 · ' + (index % 2 ? '背面' : '正面'),
    sub_pages: wide ? [2 * index + 1, 2 * index + 2] : [index + 1],
  }
}
