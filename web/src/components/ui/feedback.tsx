import type { ReactNode } from 'react'
import { AlertTriangle, Inbox, PlugZap, RefreshCw } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Button } from './primitives'
import { cn } from '@/lib/cn'
import type { ApiError } from '@/lib/api'

/* ---------------------------------------------------------------------------
   Loading / empty / error

   Three states every data view must handle, written once. The empty state is
   deliberately quiet: a page with no rows is not an error and should not shout.
--------------------------------------------------------------------------- */

export function EmptyState({
  icon,
  title,
  hint,
  action,
  className,
  compact = false,
}: {
  icon?: ReactNode
  title: string
  hint?: string
  action?: ReactNode
  className?: string
  compact?: boolean
}) {
  return (
    <div
      className={cn(
        'flex flex-col items-center justify-center text-center',
        compact ? 'gap-1.5 px-4 py-8' : 'gap-2 px-6 py-14',
        className,
      )}
    >
      <div className={cn('text-faint', compact ? 'mb-0.5' : 'mb-1')}>
        {icon ?? <Inbox size={compact ? 18 : 22} strokeWidth={1.4} aria-hidden />}
      </div>
      <div className={cn('text-ink-2', compact ? 'text-[12px]' : 'text-[13px]')}>{title}</div>
      {hint ? (
        <p className="max-w-[46ch] text-[11.5px] leading-relaxed text-faint">{hint}</p>
      ) : null}
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  )
}

export function ErrorState({
  error,
  onRetry,
  className,
}: {
  error: ApiError
  onRetry?: () => void
  className?: string
}) {
  const { t } = useTranslation()
  const offline = error.code === 'offline' || error.status === 0
  return (
    <div className={cn('flex flex-col items-start gap-3 px-1 py-10', className)}>
      <div className="flex items-center gap-2 text-fail">
        {offline ? <PlugZap size={16} aria-hidden /> : <AlertTriangle size={16} aria-hidden />}
        <span className="text-[13px]">{offline ? t('common.offline_title') : t('common.error_title')}</span>
      </div>
      <p className="max-w-[60ch] text-xs leading-relaxed text-muted">
        {offline ? t('common.offline_hint') : t('common.error_hint')}
      </p>
      <code className="max-w-full overflow-x-auto rounded-xs border border-line bg-surface-2 px-2 py-1 font-mono text-[11px] text-faint">
        {error.code} · {error.message}
      </code>
      {onRetry ? (
        <Button size="sm" icon={<RefreshCw size={12} />} onClick={onRetry}>
          {t('common.retry')}
        </Button>
      ) : null}
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('animate-pulse rounded-xs bg-surface-3', className)} />
}

export function SkeletonPanel({ rows = 4, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn('space-y-2 p-4', className)}>
      {Array.from({ length: rows }).map((_, index) => (
        <Skeleton key={index} className={cn('h-3', index === 0 ? 'w-1/3' : 'w-full')} />
      ))}
    </div>
  )
}

export function LoadingLine({ label }: { label?: string }) {
  const { t } = useTranslation()
  return (
    <div className="flex items-center gap-2.5 px-1 py-6 text-faint">
      <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent/70" />
      <span className="font-mono text-[11px] tracking-[0.08em]">{label ?? t('common.loading')}</span>
    </div>
  )
}
