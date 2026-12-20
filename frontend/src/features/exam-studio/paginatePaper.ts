import { paperSpec, type Layout } from './paperSpecs'

export type Column = { index: number; scale: number }[]
export type Page = Column[]

// Each measured block includes its section heading, so it moves with the first question.
export function paginatePaper(layout: Layout, cover: number, heights: number[]): Page[] {
  const { columns, columnHeight } = paperSpec(layout)
  const pages: Page[] = [[[]]]
  let page = pages[0]
  let col = page[0]
  let room = columnHeight - cover
  heights.forEach((height, index) => {
    while (height > room && (col.length || room < columnHeight)) {
      if (page.length === columns) {
        page = []
        pages.push(page)
      }
      col = []
      page.push(col)
      room = columnHeight - (pages.length === 1 && layout === 'a4_double' ? cover : 0)
    }
    // A single oversized block fits by scaling its entire contents uniformly.
    const scale = Math.min(1, columnHeight / Math.max(1, height))
    col.push({ index, scale })
    room -= height * scale
  })
  return pages
}
