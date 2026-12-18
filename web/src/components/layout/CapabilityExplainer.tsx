import { useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'

import { capabilityKeyFor } from './nav'
import { cn } from '@/lib/cn'

/**
 * The 30-second information layer.
 *
 * Every page answers three questions before the visitor reads any real data:
 * what this capability is, what they can actually do here, and where the data
 * on screen comes from. This component is mounted once by AppShell and reads
 * its page key from the shared nav table, so a page cannot silently opt out.
 *
 * It renders copy only. It never fetches, never invents a value, and never
 * touches the page's own state or controls.
 */

export type DataSource = 'real' | 'sample' | 'preview'

const SOURCE_CLASS: Record<DataSource, string> = {
  real: 'border-[rgba(69,220,163,.32)] bg-[rgba(69,220,163,.08)] text-pass',
  sample: 'border-[rgba(244,189,80,.32)] bg-[rgba(244,189,80,.07)] text-warn',
  preview: 'border-[rgba(78,224,200,.34)] bg-[rgba(78,224,200,.07)] text-accent',
}

const SOURCE_DOT: Record<DataSource, string> = {
  real: 'bg-pass',
  sample: 'bg-warn',
  preview: 'bg-accent',
}

function sourceOf(value: unknown): DataSource {
  return value === 'sample' || value === 'preview' ? value : 'real'
}

export function CapabilityExplainer() {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  const key = capabilityKeyFor(pathname)

  const tagline = t(`capability.pages.${key}.tagline`)
  const source = sourceOf(t(`capability.pages.${key}.source`))
  const detail = t(`capability.pages.${key}.detail`)
  const actions = [0, 1, 2].map((index) => t(`capability.pages.${key}.actions.${index}`))

  return (
    <section
      data-testid="capability-explainer"
      data-capability-key={key}
      data-source={source}
      aria-label={t('capability.aria')}
      className="mb-5 rounded-sm border border-line bg-surface-2 px-4 py-3.5 sm:px-5"
    >
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className="font-mono text-[9.5px] uppercase tracking-[0.14em] text-faint">
          {t('capability.eyebrow')}
        </span>
        <span className="h-3 w-px bg-line" aria-hidden />
        <span
          data-testid="capability-source"
          title={detail}
          className={cn(
            'inline-flex items-center gap-1.5 rounded-xs border px-1.5 py-[2px]',
            'font-mono text-[9.5px] uppercase tracking-[0.08em]',
            SOURCE_CLASS[source],
          )}
        >
          <span className={cn('h-[5px] w-[5px] rounded-full', SOURCE_DOT[source])} aria-hidden />
          {t(`capability.sources.${source}`)}
        </span>
        <span className="font-mono text-[9.5px] text-faint" title={detail}>
          {detail}
        </span>
      </div>

      <h2 className="mt-2 text-[14px] leading-relaxed text-ink sm:text-[15px]">{tagline}</h2>

      <div className="mt-2.5 flex flex-wrap items-baseline gap-x-5 gap-y-1.5">
        <span className="shrink-0 font-mono text-[9.5px] uppercase tracking-[0.12em] text-faint">
          {t('capability.actions_title')}
        </span>
        <ol className="flex flex-wrap gap-x-5 gap-y-1.5">
          {actions.map((action, index) => (
            <li key={index} className="flex items-baseline gap-1.5 text-[11.5px] text-muted">
              <span className="font-mono text-[9.5px] text-accent">{index + 1}.</span>
              {action}
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}
