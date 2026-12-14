import type { ReactNode } from 'react'

import { cn } from '@/lib/cn'

/* ---------------------------------------------------------------------------
   Page furniture

   Every page starts with the same header: a monospace kicker naming the area,
   a headline, one sentence of context, and the page's own actions on the right.
   The rule under it is the only full-width line on the page.
--------------------------------------------------------------------------- */

export interface PageHeaderProps {
  kicker: string
  title: string
  subtitle?: string
  actions?: ReactNode
  badge?: ReactNode
}

export function PageHeader({ kicker, title, subtitle, actions, badge }: PageHeaderProps) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3 border-b border-line pb-4">
      <div className="min-w-0">
        <div className="mb-1.5 flex items-center gap-2">
          <span className="kicker">{kicker}</span>
          {badge}
        </div>
        <h1 className="text-[22px] leading-tight text-ink">{title}</h1>
        {subtitle ? (
          <p className="mt-1.5 max-w-[68ch] text-xs leading-relaxed text-muted">{subtitle}</p>
        ) : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </header>
  )
}

/* ---------------------------------------------------------------------------
   Panel

   The single container primitive. `flush` removes body padding for tables and
   lists that own their own rhythm.
--------------------------------------------------------------------------- */

export interface PanelProps {
  title?: ReactNode
  meta?: ReactNode
  children: ReactNode
  flush?: boolean
  className?: string
  bodyClassName?: string
  id?: string
  tone?: 'default' | 'warn' | 'fail'
}

const PANEL_TONE = {
  default: 'border-line',
  warn: 'border-[rgba(244,189,80,.28)]',
  fail: 'border-[rgba(255,107,116,.28)]',
}

export function Panel({
  title,
  meta,
  children,
  flush = false,
  className,
  bodyClassName,
  id,
  tone = 'default',
}: PanelProps) {
  return (
    <section id={id} className={cn('panel overflow-hidden', PANEL_TONE[tone], className)}>
      {title ? (
        <header className="panel-head">
          <h2 className="label truncate">{title}</h2>
          {meta ? <div className="shrink-0 font-mono text-3xs text-faint">{meta}</div> : null}
        </header>
      ) : null}
      <div className={cn(flush ? '' : 'p-4', bodyClassName)}>{children}</div>
    </section>
  )
}

/** Numbered section header, the same device the HTML report uses. */
export function SectionTitle({
  index,
  title,
  meta,
  actions,
}: {
  index?: string
  title: ReactNode
  meta?: ReactNode
  actions?: ReactNode
}) {
  return (
    <div className="mb-3 flex items-baseline justify-between gap-4">
      <div className="flex min-w-0 items-baseline gap-3">
        {index ? <span className="font-mono text-2xs text-accent/70">{index}</span> : null}
        <h2 className="truncate text-[13px] font-medium uppercase tracking-[0.10em] text-ink-2">
          {title}
        </h2>
      </div>
      <div className="flex shrink-0 items-center gap-3">
        {meta ? <span className="font-mono text-3xs text-faint">{meta}</span> : null}
        {actions}
      </div>
    </div>
  )
}

/** A single reading: big number, unit, caption. Used across every dashboard. */
export function Reading({
  label,
  value,
  unit,
  hint,
  tone,
  className,
}: {
  label: string
  value: ReactNode
  unit?: string
  hint?: ReactNode
  tone?: string
  className?: string
}) {
  return (
    <div className={cn('min-w-0 px-4 py-3.5', className)}>
      <div className="label mb-2 truncate">{label}</div>
      <div className="flex items-baseline gap-1.5">
        <span className={cn('reading', tone)}>{value}</span>
        {unit ? <span className="font-mono text-2xs text-faint">{unit}</span> : null}
      </div>
      {hint ? <div className="mt-1.5 truncate text-3xs text-faint">{hint}</div> : null}
    </div>
  )
}
