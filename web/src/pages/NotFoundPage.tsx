import { Link } from 'react-router-dom'
import { Compass } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { BrandMark } from '@/components/layout/BrandMark'
import { cn } from '@/lib/cn'

export function NotFoundPage() {
  const { t } = useTranslation()
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center gap-4 text-center">
      <BrandMark size={34} className="text-accent/60" />
      <div>
        <div className="font-mono text-[11px] uppercase tracking-[0.18em] text-faint">404</div>
        <h1 className="mt-2 text-[18px] text-ink">{t('tasks.not_found')}</h1>
        <p className="mt-1.5 max-w-[46ch] text-[12px] leading-relaxed text-muted">{t('tasks.not_found_hint')}</p>
      </div>
      <Link
        to="/"
        className={cn(
          'mt-1 inline-flex items-center gap-2 rounded-sm border border-line bg-surface-2 px-3 py-1.5',
          'font-mono text-[11px] text-ink-2 transition-colors duration-120 hover:border-line-hard hover:text-ink',
        )}
      >
        <Compass size={12} aria-hidden />
        {t('nav.dashboard')}
      </Link>
    </div>
  )
}
