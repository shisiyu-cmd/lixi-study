import { useLayoutEffect, useRef, useState, type ComponentProps, type ReactNode } from 'react'
import { ChevronDown, UploadCloud } from 'lucide-react'
import { Pressable } from './Button'
export function Input({ className = '', type = 'text', ...props }: ComponentProps<'input'>) {
  const native = ['checkbox', 'radio', 'range', 'file', 'hidden', 'color'].includes(type)
  return (
    <input
      type={type}
      className={(native ? 'max-w-full accent-teal-700 ' : 'ui-control ') + className}
      {...props}
    />
  )
}
const SUPPORTS_BASE_SELECT =
  typeof CSS !== 'undefined' && typeof CSS.supports === 'function' && CSS.supports('appearance', 'base-select')

export function Select({ className = '', children, ...props }: ComponentProps<'select'>) {
  const control = useRef<HTMLSelectElement>(null)
  useLayoutEffect(() => {
    const el = control.current
    if (el && !props.title) el.title = el.selectedOptions[0]?.text || ''
  })
  return (
    <select ref={control} className={'ui-control ui-select ' + className} {...props}>
      {SUPPORTS_BASE_SELECT && (
        <button type="button" className="ui-select-btn">
          {/* @ts-expect-error Customizable select selectedcontent element (Chromium 135+) */}
          <selectedcontent className="ui-select-value" />
          <ChevronDown className="ui-select-chevron" size={15} aria-hidden="true" />
        </button>
      )}
      {children}
    </select>
  )
}
export function Textarea({ className = '', ...props }: ComponentProps<'textarea'>) {
  return <textarea className={'ui-control ui-textarea ' + className} {...props} />
}
export function Switch({ className = '', ...props }: Omit<ComponentProps<'input'>, 'type'>) {
  return <input type="checkbox" role="switch" className={'ui-switch ' + className} {...props} />
}
export function SegmentedControl<T extends string | number>({
  label,
  options,
  value,
  change,
  disabled = false,
  className = '',
}: {
  label: string
  options: readonly { value: T; label: ReactNode }[]
  value: T
  change: (n: T) => void
  disabled?: boolean
  className?: string
}) {
  const rail = useRef<HTMLDivElement>(null)
  const prevValue = useRef(value)
  const slideTimer = useRef<number | undefined>(undefined)
  useLayoutEffect(() => {
    const group = rail.current
    if (!group) return
    const marker = group.firstElementChild as HTMLElement | null
    if (!marker) return
    const changed = prevValue.current !== value
    prevValue.current = value
    const position = (animate: boolean) => {
      const active = group.querySelector<HTMLElement>('button[aria-pressed="true"]')
      marker.hidden = !active
      if (!active) return
      if (animate) {
        group.dataset.sliding = 'true'
        window.clearTimeout(slideTimer.current)
        slideTimer.current = window.setTimeout(() => {
          delete group.dataset.sliding
        }, 380)
      } else {
        delete group.dataset.sliding
      }
      marker.style.width = active.offsetWidth + 'px'
      marker.style.height = active.offsetHeight + 'px'
      marker.style.transform = 'translate(' + active.offsetLeft + 'px,' + active.offsetTop + 'px)'
    }
    position(changed)
    const observer = new ResizeObserver(() => position(false))
    observer.observe(group)
    group.querySelectorAll('button').forEach((el) => observer.observe(el))
    return () => {
      observer.disconnect()
      window.clearTimeout(slideTimer.current)
    }
  }, [value, options.length, className])
  return (
    <div ref={rail} role="group" aria-label={label} className={'ui-segments ' + className}>
      <span className="ui-slider" aria-hidden />
      {options.map((o) => (
        <Pressable
          key={o.value}
          type="button"
          disabled={disabled}
          aria-pressed={value === o.value}
          onClick={() => change(o.value)}
        >
          {o.label}
        </Pressable>
      ))}
    </div>
  )
}
export function FileDrop({
  label,
  files,
  choose,
  accept = 'image/*,.pdf',
  disabled = false,
}: {
  label: string
  files?: File[]
  choose: (files: File[]) => void
  accept?: string
  disabled?: boolean
}) {
  const [hover, set] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  function acceptFiles(list: FileList | null) {
    set(false)
    if (list?.length && !disabled) choose(Array.from(list))
  }
  return (
    <label
      className={
        'relative flex min-w-0 flex-1 cursor-pointer items-center justify-center gap-3 rounded-xl border border-dashed px-4 py-5 text-sm focus-within:ring-2 focus-within:ring-teal-600 ' +
        (hover ? 'bg-teal-50 border-teal-600' : 'bg-slate-50 border-slate-300 hover:border-teal-600')
      }
      onDragOver={(e) => {
        e.preventDefault()
        set(true)
      }}
      onDragLeave={() => set(false)}
      onDrop={(e) => {
        e.preventDefault()
        acceptFiles(e.dataTransfer.files)
      }}
    >
      <UploadCloud size={21} className="shrink-0 text-teal-700" />
      <span className="min-w-0 [overflow-wrap:anywhere]">
        {files?.length ? '已选择 ' + files.length + ' 份 · ' + files.map((f) => f.name).join('、') : label}
        <span className="block mt-1 text-xs text-slate-500">点击选择或拖入文件</span>
      </span>
      <Input
        ref={input}
        type="file"
        className="sr-only"
        aria-label={label}
        multiple
        accept={accept}
        disabled={disabled}
        onChange={(e) => {
          acceptFiles(e.target.files)
          e.target.value = ''
        }}
      />
    </label>
  )
}
