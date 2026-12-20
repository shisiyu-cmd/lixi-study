import type { ComponentProps, ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'
export function Card({
  className = '',
  variant = 'default',
  as: Element = 'section',
  ...props
}: Omit<ComponentProps<'section'>, 'ref'> & {
  variant?: 'default' | 'subtle' | 'elevated'
  as?: 'div' | 'section' | 'article'
}) {
  return <Element {...props} data-surface={variant} className={'ui-card ' + className} />
}
export function SectionHeader({
  title,
  description,
  action,
}: {
  title: ReactNode
  description?: ReactNode
  action?: ReactNode
}) {
  return (
    <header className="flex items-center justify-between gap-3 flex-wrap">
      <div className="min-w-0">
        <h2 className="text-base font-semibold text-slate-900">{title}</h2>
        {description && <p className="text-xs text-slate-500 mt-1 leading-5">{description}</p>}
      </div>
      {action}
    </header>
  )
}
export function MetricTile({
  label,
  icon: Icon,
  value,
  unit,
  trend,
  warn = false,
}: {
  label: string
  icon: LucideIcon
  value: ReactNode
  unit?: string
  trend?: ReactNode
  warn?: boolean
}) {
  return (
    <Card className="ui-metric gap-2 p-4">
      <div className="flex items-center justify-between gap-1 text-xs text-slate-600">
        <span>{label}</span>
        <span className={'rounded-lg p-2 ' + (warn ? 'bg-sky-50' : 'bg-teal-50')}>
          <Icon size={16} className={warn ? 'text-sky-600' : 'text-teal-700'} />
        </span>
      </div>
      <div className="flex items-baseline gap-1.5">
        <strong
          className={
            'text-2xl font-semibold tracking-tight tabular-nums ' + (warn ? 'text-sky-700' : 'text-slate-900')
          }
        >
          {value}
        </strong>
        <span className="text-xs text-slate-500">{unit}</span>
        {trend && (
          <span className="ml-auto rounded-md bg-teal-50 px-2 py-1 text-xs text-teal-800">{trend}</span>
        )}
      </div>
    </Card>
  )
}
export function Hint({ className = '', ...props }: ComponentProps<'small'>) {
  return <small className={'text-xs leading-5 text-slate-500 ' + className} {...props} />
}
export function DataTable({
  className = '',
  responsive = false,
  ...props
}: ComponentProps<'table'> & { responsive?: boolean }) {
  const table = <table className={'ui-table ' + className} {...props} />
  return responsive ? <div className="ui-records">{table}</div> : table
}
