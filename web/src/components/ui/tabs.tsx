import { cn } from '@/lib/cn'

export interface TabItem<T extends string = string> {
  id: T
  label: string
  count?: number
}

/** Underline tabs. The indicator is the accent, not a filled pill. */
export function Tabs<T extends string>({
  items,
  value,
  onChange,
  className,
}: {
  items: TabItem<T>[]
  value: T
  onChange: (id: T) => void
  className?: string
}) {
  return (
    <div role="tablist" className={cn('flex items-center gap-1 border-b border-line', className)}>
      {items.map((item) => {
        const active = item.id === value
        return (
          <button
            key={item.id}
            role="tab"
            type="button"
            aria-selected={active}
            onClick={() => onChange(item.id)}
            className={cn(
              'relative -mb-px select-none border-b px-2.5 py-2 text-[12px] transition-colors duration-120',
              active
                ? 'border-accent text-ink'
                : 'border-transparent text-muted hover:text-ink-2',
            )}
          >
            {item.label}
            {item.count !== undefined ? (
              <span
                className={cn(
                  'ml-1.5 font-mono text-[10px] tabular-nums',
                  active ? 'text-accent/80' : 'text-faint',
                )}
              >
                {item.count}
              </span>
            ) : null}
          </button>
        )
      })}
    </div>
  )
}

/** Segmented control: a small set of mutually exclusive views. */
export function Segmented<T extends string>({
  items,
  value,
  onChange,
  size = 'md',
  full = false,
  className,
}: {
  items: Array<{ id: T; label: string; title?: string; disabled?: boolean }>
  value: T
  onChange: (id: T) => void
  size?: 'sm' | 'md'
  full?: boolean
  className?: string
}) {
  return (
    <div
      className={cn(
        'items-center gap-0.5 rounded-sm border border-line bg-surface-2 p-0.5',
        full ? 'flex w-full' : 'inline-flex',
        className,
      )}
    >
      {items.map((item) => {
        const active = item.id === value
        return (
          <button
            key={item.id}
            type="button"
            title={item.title}
            disabled={item.disabled}
            onClick={() => onChange(item.id)}
            className={cn(
              'rounded-xs font-mono uppercase tracking-[0.06em] transition-colors duration-120',
              full && 'flex-1 whitespace-nowrap text-center',
              size === 'sm' ? 'px-1.5 py-[2px] text-[10px]' : 'px-2 py-1 text-[11px]',
              active
                ? 'bg-surface-4 text-ink'
                : 'text-faint hover:text-ink-2',
              item.disabled && 'cursor-not-allowed opacity-40 hover:text-faint',
            )}
          >
            {item.label}
          </button>
        )
      })}
    </div>
  )
}
