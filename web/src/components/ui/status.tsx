import type { ReactNode } from 'react'
import { ShieldAlert, ShieldCheck, ShieldOff, ShieldQuestion } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { cn } from '@/lib/cn'
import { TONE_CLASS, type Tone, execTone, integrityTone, verdictTone } from '@/lib/tone'
import type { ExecState, IntegrityState, Verdict } from '@/lib/types'

/* ---------------------------------------------------------------------------
   Status language

   Three signals, three glyph shapes. This is the one rule the whole product
   depends on being legible at a glance:

     square   execution state   (did the process finish?)
     circle   verdict           (what did it conclude?)
     shield   evidence integrity(did the proof survive?)

   If a chip in this file loses its shape, the signals start blending -- which
   is the exact failure the report page was rebuilt to fix.
--------------------------------------------------------------------------- */

function Chip({
  tone,
  children,
  mark,
  title,
  solid = false,
  dashed = false,
  className,
}: {
  tone: Tone
  children: ReactNode
  mark?: ReactNode
  title?: string
  solid?: boolean
  dashed?: boolean
  className?: string
}) {
  const palette = TONE_CLASS[tone]
  return (
    <span
      title={title}
      className={cn(
        'inline-flex items-center gap-1.5 whitespace-nowrap rounded-xs border px-1.5 py-[2px]',
        'font-mono text-[10px] uppercase leading-[14px] tracking-[0.06em]',
        dashed ? cn('border-dashed', palette.text, 'bg-transparent') : palette.chip,
        solid && 'border-transparent font-semibold',
        solid && tone === 'fail' && 'bg-fail text-[#12070a]',
        solid && tone === 'warn' && 'bg-warn text-[#1a1405]',
        solid && tone === 'pass' && 'bg-pass text-[#04140d]',
        className,
      )}
    >
      {mark}
      {children}
    </span>
  )
}

export function VerdictChip({ verdict, className }: { verdict: Verdict | null; className?: string }) {
  const { t } = useTranslation()
  const tone = verdictTone(verdict)
  if (!verdict) {
    return (
      <Chip tone="neutral" dashed title="no verdict recorded" className={className}
        mark={<span className="h-[6px] w-[6px] rounded-full border border-current opacity-60" />}>
        {t('status.no_verdict')}
      </Chip>
    )
  }
  return (
    <Chip
      tone={tone}
      title={t(`status.${verdict}_hint`)}
      className={className}
      mark={<span className={cn('h-[6px] w-[6px] rounded-full', TONE_CLASS[tone].dot)} />}
    >
      {t(`status.${verdict}`)}
    </Chip>
  )
}

export function ExecChip({ state, className }: { state: ExecState; className?: string }) {
  const { t } = useTranslation()
  const tone = execTone(state)
  return (
    <Chip
      tone={tone}
      className={className}
      title={`exec_${state}`}
      mark={<span className={cn('h-[6px] w-[6px] rounded-[1px]', TONE_CLASS[tone].dot)} />}
    >
      {t(`exec.${state}`)}
    </Chip>
  )
}

const INTEGRITY_ICON: Record<IntegrityState, typeof ShieldCheck> = {
  ok: ShieldCheck,
  broken: ShieldAlert,
  none: ShieldOff,
  unchecked: ShieldQuestion,
}

export function IntegrityChip({
  state,
  className,
  label,
}: {
  state: IntegrityState
  className?: string
  label?: string
}) {
  const { t } = useTranslation()
  const tone = integrityTone(state)
  const Icon = INTEGRITY_ICON[state]
  const emphasised = state === 'broken' || state === 'unchecked' || state === 'none'
  return (
    <Chip
      tone={tone}
      solid={state === 'broken'}
      dashed={state === 'none'}
      className={cn(emphasised && state !== 'broken' && 'font-semibold', className)}
      title={t(`integrity.${state}_hint`)}
      mark={<Icon size={11} strokeWidth={2} aria-hidden />}
    >
      {label ?? t(`integrity.${state}`)}
    </Chip>
  )
}

/** Always visible on placeholder content. Never on real data. */
export function DemoChip({ className }: { className?: string }) {
  const { t } = useTranslation()
  return (
    <span
      title={t('common.demo_data_hint')}
      className={cn(
        'inline-flex items-center gap-1 rounded-xs border border-dashed border-[rgba(244,189,80,.45)]',
        'px-1.5 py-[2px] font-mono text-[10px] uppercase leading-[14px] tracking-[0.08em] text-warn',
        className,
      )}
    >
      <span className="h-[5px] w-[5px] rounded-full bg-warn/70" />
      {t('common.demo_data')}
    </span>
  )
}

/** Marks a control or panel whose backend is not connected yet. */
export function ReservedChip({ className, text }: { className?: string; text?: string }) {
  const { t } = useTranslation()
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-xs border border-dashed border-line-hard',
        'px-1.5 py-[2px] font-mono text-[10px] uppercase leading-[14px] tracking-[0.08em] text-faint',
        className,
      )}
    >
      {text ?? t('common.reserved')}
    </span>
  )
}

export function CountPill({ value, tone = 'neutral' }: { value: number; tone?: Tone }) {
  return (
    <span
      className={cn(
        'inline-flex h-[17px] min-w-[20px] items-center justify-center rounded-xs px-1',
        'font-mono text-[10px] tabular-nums',
        TONE_CLASS[tone].chip,
      )}
    >
      {value}
    </span>
  )
}

export function ToneDot({ tone, className }: { tone: Tone; className?: string }) {
  return <span className={cn('h-1.5 w-1.5 rounded-full', TONE_CLASS[tone].dot, className)} />
}
