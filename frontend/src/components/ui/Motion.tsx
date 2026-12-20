import type { ReactNode } from 'react'

export function Collapse({ open, children, id }: { open: boolean; children: ReactNode; id?: string }) {
  return (
    <div className="ui-collapse" id={id} data-open={open} inert={!open} aria-hidden={!open}>
      <div>{children}</div>
    </div>
  )
}

export function masteryTone(value: number) {
  return value >= 75 ? 'high' : value >= 60 ? 'mid' : 'low'
}

export function Meter({
  value,
  target,
  label,
  alert = false,
}: {
  value: number
  target?: number
  label: string
  alert?: boolean
}) {
  if (!Number.isFinite(value)) return <span className="text-xs text-slate-600">暂无数据</span>
  const clamp = (n: number) => Math.max(0, Math.min(100, n))
  return (
    <span
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={clamp(value)}
      className="ui-meter"
      data-tone={alert ? 'low' : masteryTone(value)}
    >
      {target !== undefined && Number.isFinite(target) && (
        <span className="ui-goal" style={{ width: clamp(target) + '%' }} />
      )}
      <span className="ui-fill" style={{ width: clamp(value) + '%' }} />
    </span>
  )
}
