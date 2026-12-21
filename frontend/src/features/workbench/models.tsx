import { type Kind } from '../../components/Answers'
import type { CheckpointRow } from '../../desktop/RecentDocsModal'
import { type Classroom, type StageType, type Student, type SubjectType } from '../../types'

export type Item = {
  kind: Kind
  node: number
  stem: string
  points: number
  choices: string[]
  unit: string
  key: string
  solution: string
  rubric: { name: string; points: number }[]
}
export type Master = {
  id?: number
  version: number
  title: string
  items: Item[]
  stage: StageType
  subject: SubjectType
}
export type Props = {
  subject: SubjectType
  change: (s: SubjectType) => void
  options: SubjectType[]
  students: Student[]
  classes: Classroom[]
  published: (id: number) => void
  dirty: (v: boolean) => void
  pendingCheckpoint?: CheckpointRow | null
  onCheckpointConsumed?: () => void
}
export const blank = (node: number, kind: Kind = 'number'): Item => ({
  node,
  kind,
  stem: '',
  points: 5,
  choices: kind === 'choice' ? ['', '', '', ''] : [],
  unit: '',
  key: '',
  solution: '',
  rubric:
    kind === 'manual'
      ? [
          { name: '列出关系式', points: 2 },
          { name: '求解并作答', points: 3 },
        ]
      : [],
})
