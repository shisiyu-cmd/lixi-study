import { LoaderCircle } from 'lucide-react'
import type { ComponentProps } from 'react'

type Native = ComponentProps<'button'>
type Props = Native & {
  variant?: 'primary' | 'secondary' | 'ai' | 'glass' | 'ghost' | 'danger'
  size?: 'sm' | 'md' | 'lg'
  loading?: boolean
}

// Unframed interactive rows and navigation keep native form semantics.
export function Pressable({ className = '', ...props }: Native) {
  return <button className={'ui-press ' + className} {...props} />
}
export function Button({
  variant = 'secondary',
  size = 'md',
  loading = false,
  disabled,
  children,
  className = '',
  ...props
}: Props) {
  return (
    <Pressable
      {...props}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={['ui-btn', 'ui-' + variant, 'ui-' + size, className].join(' ')}
    >
      {loading && <LoaderCircle className="size-4 animate-spin" aria-hidden />}
      {children}
    </Pressable>
  )
}
