import { cn } from '@/lib/cn'
import { TONE_CLASS, TONE_HEX, type Tone } from '@/lib/tone'

/* ---------------------------------------------------------------------------
   Data display

   Hand-drawn because the shapes here are specific: a proportional status
   spectrum, a ring for "verified / total", thin meters for budgets. A chart
   library would add 300 KB and every one of these would still need a custom
   formatter.
--------------------------------------------------------------------------- */

export interface Segment {
  tone: Tone
  value: number
  label?: string
}

/**
 * Proportional bar. Segments with value 0 are dropped -- an empty band still
 * draws a 1px sliver otherwise, which reads as "one item".
 */
export function Spectrum({
  segments,
  height = 7,
  className,
  gap = 2,
}: {
  segments: Segment[]
  height?: number
  className?: string
  gap?: number
}) {
  const total = segments.reduce((sum, s) => sum + s.value, 0)
  const visible = segments.filter((s) => s.value > 0)
  if (total === 0) {
    return (
      <div
        className={cn('w-full rounded-xs border border-dashed border-line', className)}
        style={{ height }}
      />
    )
  }
  return (
    <div className={cn('flex w-full items-stretch', className)} style={{ height, gap }}>
      {visible.map((segment) => (
        <div
          key={segment.tone + String(segment.value)}
          title={segment.label ? `${segment.label}: ${segment.value}` : String(segment.value)}
          className={cn('rounded-xs', TONE_CLASS[segment.tone].dot)}
          style={{ flexGrow: segment.value, flexBasis: 0, minWidth: 3 }}
        />
      ))}
    </div>
  )
}

/** Horizontal meter with a track. Used for budgets and progress. */
export function Meter({
  value,
  max = 100,
  tone = 'accent',
  height = 5,
  className,
}: {
  value: number
  max?: number
  tone?: Tone
  height?: number
  className?: string
}) {
  const ratio = max > 0 ? Math.max(0, Math.min(1, value / max)) : 0
  return (
    <div
      className={cn('w-full overflow-hidden rounded-xs bg-surface-3', className)}
      style={{ height }}
      role="progressbar"
      aria-valuenow={Math.round(ratio * 100)}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <div
        className={cn('h-full rounded-xs transition-[width] duration-200', TONE_CLASS[tone].dot)}
        style={{ width: `${ratio * 100}%` }}
      />
    </div>
  )
}

/** Ring gauge: `value` of `max`, with the reading in the middle. */
export function Ring({
  value,
  max,
  size = 56,
  stroke = 4,
  tone = 'pass',
  label,
  className,
}: {
  value: number
  max: number
  size?: number
  stroke?: number
  tone?: Tone
  label?: string
  className?: string
}) {
  const radius = (size - stroke) / 2
  const circumference = 2 * Math.PI * radius
  const ratio = max > 0 ? Math.min(1, Math.max(0, value / max)) : 0
  return (
    <div className={cn('relative inline-flex items-center justify-center', className)} style={{ width: size, height: size }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="-rotate-90">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="rgba(150,172,200,.16)"
          strokeWidth={stroke}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={TONE_HEX[tone]}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - ratio)}
          className="transition-[stroke-dashoffset] duration-200"
        />
      </svg>
      <span className="absolute font-mono text-[11px] tabular-nums text-ink">
        {label ?? Math.round(ratio * 100) + '%'}
      </span>
    </div>
  )
}

/** Twelve thin bars. Shape only: the count is in the caption, never implied. */
export function MiniBars({
  values,
  tone = 'accent',
  height = 22,
  className,
}: {
  values: number[]
  tone?: Tone
  height?: number
  className?: string
}) {
  const peak = Math.max(1, ...values)
  return (
    <div className={cn('flex items-end gap-[3px]', className)} style={{ height }}>
      {values.map((value, index) => (
        <div
          key={index}
          className={cn('flex-1 rounded-[1px]', value > 0 ? TONE_CLASS[tone].dot : 'bg-line')}
          style={{
            height: value > 0 ? `${Math.max(12, (value / peak) * 100)}%` : '2px',
            opacity: value > 0 ? 0.55 + (value / peak) * 0.45 : 1,
          }}
        />
      ))}
    </div>
  )
}

/** Labelled legend row for a Spectrum. */
export function Legend({
  items,
  className,
}: {
  items: Array<{ tone: Tone; label: string; value: number | string }>
  className?: string
}) {
  return (
    <div className={cn('flex flex-wrap items-center gap-x-4 gap-y-1.5', className)}>
      {items.map((item) => (
        <div key={item.label} className="flex items-center gap-1.5">
          <span className={cn('h-[6px] w-[6px] rounded-[1px]', TONE_CLASS[item.tone].dot)} />
          <span className="text-[11px] uppercase tracking-[0.04em] text-muted">{item.label}</span>
          <span className="font-mono text-[11px] tabular-nums text-ink-2">{item.value}</span>
        </div>
      ))}
    </div>
  )
}
