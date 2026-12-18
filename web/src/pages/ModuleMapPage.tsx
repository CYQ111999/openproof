import { Link } from 'react-router-dom'
import { ArrowUpRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { FLAT_NAV, NAV } from '@/components/layout/nav'
import { PageHeader, Panel } from '@/components/ui/panel'

/**
 * A text-first index over the same nav table the sidebar uses. The SVG is a
 * static text asset generated from real source modules; it is not a data
 * visualisation and carries no scan results.
 */
export function ModuleMapPage() {
  const { t } = useTranslation()

  return (
    <div className="space-y-5">
      <PageHeader
        kicker={t('moduleMap.kicker')}
        title={t('moduleMap.title')}
        subtitle={t('moduleMap.subtitle')}
      />

      <Panel>
        <img
          src="/module-map.svg"
          alt={t('moduleMap.alt')}
          className="w-full rounded-sm border border-line bg-bg"
        />
        <p className="mt-3 text-[11px] leading-relaxed text-faint">{t('moduleMap.note')}</p>
      </Panel>

      <section>
        <h2 className="mb-3 font-mono text-[10px] uppercase tracking-[0.14em] text-faint">
          {t('moduleMap.pages_title')}
        </h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {NAV.map((group) => (
            <Panel key={group.key} title={t(`nav.${group.key}`)}>
              <ul className="space-y-1">
                {group.items.map((item) => (
                  <li key={item.to}>
                    <Link
                      to={item.to}
                      className="group flex items-center justify-between rounded-xs px-1.5 py-1 text-[11.5px] text-muted transition-colors duration-120 hover:bg-accent-soft hover:text-ink"
                    >
                      <span>{t(`nav.${item.key}`)}</span>
                      <ArrowUpRight size={11} className="text-faint group-hover:text-accent" aria-hidden />
                    </Link>
                  </li>
                ))}
              </ul>
            </Panel>
          ))}
          <Panel title={t('nav.settings')}>
            <Link
              to={FLAT_NAV[FLAT_NAV.length - 1].to}
              className="group flex items-center justify-between rounded-xs px-1.5 py-1 text-[11.5px] text-muted transition-colors duration-120 hover:bg-accent-soft hover:text-ink"
            >
              <span>{t('nav.settings')}</span>
              <ArrowUpRight size={11} className="text-faint group-hover:text-accent" aria-hidden />
            </Link>
          </Panel>
        </div>
      </section>
    </div>
  )
}
