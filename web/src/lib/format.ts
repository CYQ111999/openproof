/**
 * Locale-aware formatting.
 *
 * Nothing in the UI calls `Date.prototype.toLocaleString` directly: the
 * language switch has to change dates and numbers too, and one helper is the
 * only way to guarantee that.
 */

const LOCALE_TAG: Record<string, string> = {
  'zh-CN': 'zh-CN',
  en: 'en-GB',
}

function tag(locale: string): string {
  return LOCALE_TAG[locale] ?? locale
}

export function formatDateTime(iso: string | null | undefined, locale: string): string {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return new Intl.DateTimeFormat(tag(locale), {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date)
}

export function formatTime(iso: string | null | undefined, locale: string): string {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return new Intl.DateTimeFormat(tag(locale), {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date)
}

export function formatDate(iso: string | null | undefined, locale: string): string {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return new Intl.DateTimeFormat(tag(locale), {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(date)
}

const RELATIVE_UNITS: Array<[Intl.RelativeTimeFormatUnit, number]> = [
  ['second', 60],
  ['minute', 60],
  ['hour', 24],
  ['day', 7],
  ['week', 4.348],
  ['month', 12],
  ['year', Number.POSITIVE_INFINITY],
]

export function formatRelative(
  iso: string | null | undefined,
  locale: string,
  now: number = Date.now(),
): string {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  let delta = (date.getTime() - now) / 1000
  const formatter = new Intl.RelativeTimeFormat(tag(locale), { numeric: 'auto' })
  for (const [unit, step] of RELATIVE_UNITS) {
    if (Math.abs(delta) < step || step === Number.POSITIVE_INFINITY) {
      return formatter.format(Math.round(delta), unit)
    }
    delta /= step
  }
  return formatter.format(Math.round(delta), 'year')
}

/**
 * Compact relative time for table cells.
 *
 * `Intl.RelativeTimeFormat` writes "58 minutes ago", which wraps a 96px column
 * and makes every row a different height. Tables get the short form; prose and
 * detail views keep the full one.
 */
export function formatRelativeShort(
  iso: string | null | undefined,
  locale: string,
  now: number = Date.now(),
): string {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  const seconds = Math.round((now - date.getTime()) / 1000)
  const english = tag(locale).startsWith('en')

  if (seconds < 45) return english ? 'just now' : '刚刚'
  if (seconds < 3600) {
    const minutes = Math.max(1, Math.round(seconds / 60))
    return english ? `${minutes}m ago` : `${minutes} 分钟前`
  }
  if (seconds < 86_400) {
    const hours = Math.round(seconds / 3600)
    return english ? `${hours}h ago` : `${hours} 小时前`
  }
  if (seconds < 2_592_000) {
    const days = Math.round(seconds / 86_400)
    return english ? `${days}d ago` : `${days} 天前`
  }
  return formatDate(iso, locale)
}

export function formatNumber(value: number, locale: string): string {
  return new Intl.NumberFormat(tag(locale)).format(value)
}

export function formatBytes(bytes: number | null | undefined, locale: string): string {
  if (bytes === null || bytes === undefined) return '—'
  if (bytes < 1024) return `${formatNumber(bytes, locale)} B`
  const units = ['KB', 'MB', 'GB']
  let value = bytes / 1024
  let index = 0
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024
    index += 1
  }
  const digits = value < 10 ? 1 : 0
  return `${new Intl.NumberFormat(tag(locale), {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value)} ${units[index]}`
}

/** Monospace-friendly duration: `820ms`, `1.2s`, `3m 12s`. */
export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return '—'
  if (ms < 1000) return `${Math.round(ms)}ms`
  if (ms < 60_000) return `${(ms / 1000).toFixed(ms < 10_000 ? 1 : 0)}s`
  const minutes = Math.floor(ms / 60_000)
  const seconds = Math.round((ms % 60_000) / 1000)
  return seconds ? `${minutes}m ${seconds}s` : `${minutes}m`
}

/** `20261214T073259` style stamps are shown as-is; only ISO gets shortened. */
export function shortId(value: string, keep = 8): string {
  if (value.length <= keep * 2 + 1) return value
  return `${value.slice(0, keep)}…${value.slice(-keep)}`
}
