import { SegmentedControl } from '../../components/ui'
import { SUBJECT_META, type SubjectType } from '../../types'

import { Calculator, Atom, FlaskConical, Leaf } from 'lucide-react'
const icons = { math: Calculator, physics: Atom, chemistry: FlaskConical, biology: Leaf }
export const subjects = Object.keys(SUBJECT_META) as SubjectType[]
export function Subjects({
  value,
  change,
  options = subjects,
}: {
  value: SubjectType
  change: (s: SubjectType) => void
  options?: SubjectType[]
}) {
  return (
    <SegmentedControl
      label="学科"
      className={'subject-picker subject-' + value}
      value={value}
      change={change}
      options={options.map((s) => {
        const Icon = icons[s]
        return {
          value: s,
          label: (
            <>
              <Icon size={15} />
              {SUBJECT_META[s].label}
            </>
          ),
        }
      })}
    />
  )
}
