import type { StageType } from '../../types'

export type Assignment = {
  id: number
  title: string
  date: string
  due: string | null
  mode: string
  stage: StageType
  total: number
  count: number
  count_min: number
  total_min: number
  students: {
    id: number
    name: string
    sid: string
    total: number
    revision: number
    count: number
    score: number | null
    submission: number | null
    status: string
  }[]
}

function range(min: number, max: number) {
  return min < max ? min + '–' + max : String(max)
}

export function assignmentSize(a: Assignment) {
  return range(a.count_min, a.count) + ' 题 · ' + range(a.total_min, a.total) + ' 分'
}
