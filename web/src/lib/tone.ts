import type { ExecState, IntegrityState, Verdict } from './types'

/** Semantic tone names. Components map a tone to colour; nothing else does. */
export type Tone = 'pass' | 'warn' | 'fail' | 'error' | 'skip' | 'neutral' | 'accent'

export const VERDICT_TONE: Record<Verdict, Tone> = {
  PASS: 'pass',
  WARNING: 'warn',
  FAIL: 'fail',
  ERROR: 'error',
  SKIPPED: 'skip',
}

export function verdictTone(verdict: Verdict | null | undefined): Tone {
  if (!verdict) return 'neutral'
  return VERDICT_TONE[verdict] ?? 'neutral'
}

export const STATE_TONE: Record<ExecState, Tone> = {
  queued: 'skip',
  running: 'accent',
  succeeded: 'pass',
  failed: 'fail',
  cancelled: 'skip',
}

export function integrityTone(state: IntegrityState): Tone {
  return INTEGRITY_TONE[state] ?? 'neutral'
}

export function execTone(state: ExecState): Tone {
  return STATE_TONE[state] ?? 'neutral'
}

export const INTEGRITY_TONE: Record<IntegrityState, Tone> = {
  ok: 'pass',
  broken: 'fail',
  none: 'skip',
  unchecked: 'warn',
}

/** Tailwind classes per tone. One table, so a colour can never drift. */
export const TONE_CLASS: Record<Tone, { text: string; dot: string; chip: string; border: string; bg: string }> = {
  pass: {
    text: 'text-pass',
    dot: 'bg-pass',
    chip: 'border-[rgba(69,209,149,.30)] bg-[rgba(69,209,149,.09)] text-pass',
    border: 'border-[rgba(69,209,149,.30)]',
    bg: 'bg-[rgba(69,209,149,.09)]',
  },
  warn: {
    text: 'text-warn',
    dot: 'bg-warn',
    chip: 'border-[rgba(244,189,80,.30)] bg-[rgba(244,189,80,.09)] text-warn',
    border: 'border-[rgba(244,189,80,.30)]',
    bg: 'bg-[rgba(244,189,80,.09)]',
  },
  fail: {
    text: 'text-fail',
    dot: 'bg-fail',
    chip: 'border-[rgba(255,107,116,.32)] bg-[rgba(255,107,116,.09)] text-fail',
    border: 'border-[rgba(255,107,116,.32)]',
    bg: 'bg-[rgba(255,107,116,.09)]',
  },
  error: {
    text: 'text-error',
    dot: 'bg-error',
    chip: 'border-[rgba(169,155,240,.30)] bg-[rgba(169,155,240,.10)] text-error',
    border: 'border-[rgba(169,155,240,.30)]',
    bg: 'bg-[rgba(169,155,240,.10)]',
  },
  skip: {
    text: 'text-skip',
    dot: 'bg-skip',
    chip: 'border-[rgba(139,152,171,.24)] bg-[rgba(139,152,171,.08)] text-skip',
    border: 'border-[rgba(139,152,171,.24)]',
    bg: 'bg-[rgba(139,152,171,.08)]',
  },
  accent: {
    text: 'text-accent',
    dot: 'bg-accent',
    chip: 'border-[rgba(78,224,200,.30)] bg-[rgba(78,224,200,.10)] text-accent',
    border: 'border-[rgba(78,224,200,.30)]',
    bg: 'bg-[rgba(78,224,200,.10)]',
  },
  neutral: {
    text: 'text-ink-2',
    dot: 'bg-skip',
    chip: 'border-line bg-surface-2 text-ink-2',
    border: 'border-line',
    bg: 'bg-surface-2',
  },
}

/** Raw hex per tone, for SVG strokes and canvas fills. */
export const TONE_HEX: Record<Tone, string> = {
  pass: '#45d195',
  warn: '#f4bd50',
  fail: '#ff6b74',
  error: '#a99bf0',
  skip: '#8b98ab',
  accent: '#4ee0c8',
  neutral: '#7e8ca0',
}
