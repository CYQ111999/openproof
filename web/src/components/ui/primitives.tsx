import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from 'react'
import { forwardRef } from 'react'
import { Loader2 } from 'lucide-react'

import { cn } from '@/lib/cn'

/* ---------------------------------------------------------------------------
   Buttons

   Four variants, three sizes. Nothing else. A verification tool does not need
   eleven button styles, and every extra one is a place for the visual language
   to drift.
--------------------------------------------------------------------------- */

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'
type Size = 'sm' | 'md'

const VARIANT: Record<Variant, string> = {
  primary:
    'bg-accent-soft text-accent border-[rgba(78,224,200,.34)] hover:bg-[rgba(78,224,200,.18)] hover:border-[rgba(78,224,200,.55)]',
  secondary:
    'bg-surface-2 text-ink border-line hover:bg-surface-3 hover:border-line-hard',
  ghost:
    'bg-transparent text-ink-2 border-transparent hover:bg-surface-2 hover:text-ink',
  danger:
    'bg-[rgba(255,107,116,.09)] text-fail border-[rgba(255,107,116,.30)] hover:bg-[rgba(255,107,116,.16)]',
}

const SIZE: Record<Size, string> = {
  sm: 'h-7 px-2.5 text-[11.5px] gap-1.5',
  md: 'h-8 px-3 text-xs gap-2',
}

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant
  size?: Size
  icon?: ReactNode
  loading?: boolean
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = 'secondary', size = 'md', icon, loading, className, children, disabled, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type="button"
      disabled={disabled || loading}
      className={cn(
        'inline-flex select-none items-center justify-center whitespace-nowrap rounded-sm border',
        'font-sans font-medium transition-colors duration-120',
        'focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-2 focus-visible:outline-accent',
        'disabled:cursor-not-allowed disabled:opacity-45',
        VARIANT[variant],
        SIZE[size],
        className,
      )}
      {...rest}
    >
      {loading ? <Loader2 size={13} className="animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  )
})

/* ---------------------------------------------------------------------------
   Form controls
--------------------------------------------------------------------------- */

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  function Input({ className, ...rest }, ref) {
    return (
      <input
        ref={ref}
        className={cn(
          'h-8 w-full rounded-sm border border-line bg-surface-2 px-2.5 text-xs text-ink',
          'placeholder:text-faint',
          'transition-colors duration-120 hover:border-line-hard focus:border-accent/60',
          'focus:outline-none',
          className,
        )}
        {...rest}
      />
    )
  },
)

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(
  function Select({ className, children, ...rest }, ref) {
    return (
      <select
        ref={ref}
        className={cn(
          'h-8 cursor-pointer appearance-none rounded-sm border border-line bg-surface-2 pl-2.5 pr-7 text-xs text-ink',
          'transition-colors duration-120 hover:border-line-hard focus:border-accent/60 focus:outline-none',
          // The chevron is drawn with a background gradient so the control has
          // no image dependency and keeps working with the CSP.
          "bg-[url(\"data:image/svg+xml;charset=utf-8,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6' viewBox='0 0 10 6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%237e8ca0' stroke-width='1.2' stroke-linecap='round'/%3E%3C/svg%3E\")]",
          'bg-[position:right_9px_center] bg-no-repeat',
          className,
        )}
        {...rest}
      >
        {children}
      </select>
    )
  },
)

export const Textarea = forwardRef<HTMLTextAreaElement, React.TextareaHTMLAttributes<HTMLTextAreaElement>>(
  function Textarea({ className, ...rest }, ref) {
    return (
      <textarea
        ref={ref}
        className={cn(
          'w-full resize-none rounded-sm border border-line bg-surface-2 px-2.5 py-2 text-xs text-ink',
          'placeholder:text-faint transition-colors duration-120',
          'hover:border-line-hard focus:border-accent/60 focus:outline-none',
          className,
        )}
        {...rest}
      />
    )
  },
)

export function Kbd({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <kbd
      className={cn(
        'inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-xs border border-line',
        'bg-surface-3 px-1 font-mono text-[10px] leading-none text-muted',
        className,
      )}
    >
      {children}
    </kbd>
  )
}

export function Separator({ className, vertical = false }: { className?: string; vertical?: boolean }) {
  return (
    <div
      role="separator"
      className={cn(vertical ? 'h-4 w-px bg-line' : 'h-px w-full bg-line', className)}
    />
  )
}
