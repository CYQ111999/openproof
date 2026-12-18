import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Menu, Search, WifiOff } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { BrandMark } from './BrandMark'
import { CapabilityExplainer } from './CapabilityExplainer'
import { CommandPalette } from './CommandPalette'
import { LangSwitch } from './LangSwitch'
import { Sidebar } from './Sidebar'
import { FLAT_NAV, titleFor } from './nav'
import { Kbd } from '@/components/ui/primitives'
import { ApiError, api } from '@/lib/api'
import { cn } from '@/lib/cn'
import { useAsync } from '@/lib/hooks'
import type { Health, Overview } from '@/lib/types'

const COLLAPSE_KEY = 'openproof.sidebar.collapsed'

function readCollapsed(): boolean {
  try {
    return window.localStorage.getItem(COLLAPSE_KEY) === '1'
  } catch {
    return false
  }
}

/* ---------------------------------------------------------------------------
   Top bar

   Breadcrumb, the palette trigger and the language switch. The connection dot
   is driven by a real poll of /api/health -- a static green light would be the
   kind of fake liveness this product is built to avoid.
--------------------------------------------------------------------------- */

function Topbar({
  onOpenMenu,
  onOpenPalette,
  health,
  onRetryHealth,
}: {
  onOpenMenu: () => void
  onOpenPalette: () => void
  health: Health | null
  onRetryHealth: () => void
}) {
  const { t } = useTranslation()
  const location = useLocation()

  const crumbs = useMemo(() => {
    const segments = location.pathname.split('/').filter(Boolean)
    if (segments.length === 0) return [{ label: t('nav.dashboard'), to: '/' }]
    const first = '/' + segments[0]
    const root = FLAT_NAV.find((item) => item.to === first)
    const list = [{ label: root ? t(`nav.${root.key}`) : titleFor(first, t), to: first }]
    if (segments.length > 1) {
      list.push({ label: decodeURIComponent(segments.slice(1).join('/')), to: location.pathname })
    }
    return list
  }, [location.pathname, t])

  const offline = health === null

  return (
    <header className="sticky top-0 z-30 flex h-[52px] shrink-0 items-center gap-2 border-b border-line bg-bg/88 px-3 backdrop-blur-md sm:px-4">
      <button
        type="button"
        onClick={onOpenMenu}
        className="-ml-1 rounded-sm p-1.5 text-muted transition-colors duration-120 hover:bg-surface-2 hover:text-ink md:hidden"
        aria-label={t('nav.open_menu')}
      >
        <Menu size={16} />
      </button>

      <nav aria-label="breadcrumb" className="flex min-w-0 items-center gap-1.5">
        <Link
          to="/"
          aria-label="OpenProof"
          className="hidden shrink-0 text-faint transition-colors duration-120 hover:text-accent sm:block"
        >
          <BrandMark size={13} />
        </Link>
        <span className="hidden text-faint/50 sm:block">/</span>
        {crumbs.map((crumb, index) => {
          const last = index === crumbs.length - 1
          return (
            <span key={crumb.to + index} className="flex min-w-0 items-center gap-1.5">
              {last ? (
                <span className="truncate text-[12.5px] text-ink">{crumb.label}</span>
              ) : (
                <Link
                  to={crumb.to}
                  className="truncate text-[12.5px] text-muted transition-colors duration-120 hover:text-ink-2"
                >
                  {crumb.label}
                </Link>
              )}
              {!last ? <span className="text-faint/50">/</span> : null}
            </span>
          )
        })}
      </nav>

      <div className="ml-auto flex items-center gap-1.5">
        <button
          type="button"
          onClick={onOpenPalette}
          className={cn(
            'group flex h-7 items-center gap-2 rounded-sm border border-line bg-surface-2 pl-2 pr-1.5',
            'text-faint transition-colors duration-120 hover:border-line-hard hover:text-ink-2',
          )}
          aria-label={t('nav.search')}
        >
          <Search size={12} aria-hidden />
          <span className="hidden text-[11.5px] sm:block">{t('nav.search')}</span>
          <Kbd className="hidden sm:inline-flex">⌘K</Kbd>
        </button>

        <span className="mx-1 hidden h-4 w-px bg-line sm:block" />

        <LangSwitch />

        <button
          type="button"
          onClick={offline ? onRetryHealth : undefined}
          title={
            offline
              ? `${t('common.offline_title')} — ${t('common.retry')}`
              : `${t('settings.connected')} · ${health?.version}`
          }
          className={cn(
            'ml-0.5 hidden h-7 items-center gap-1.5 rounded-sm border px-2 font-mono text-[10px] uppercase tracking-[0.08em] sm:flex',
            offline
              ? 'cursor-pointer border-[rgba(255,107,116,.30)] bg-[rgba(255,107,116,.09)] text-fail'
              : 'border-line bg-surface-2 text-muted',
          )}
        >
          {offline ? <WifiOff size={11} aria-hidden /> : <span className="h-[5px] w-[5px] rounded-full bg-pass" />}
          {offline ? t('common.unavailable') : t('settings.connected')}
        </button>
      </div>
    </header>
  )
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { t } = useTranslation()
  const location = useLocation()
  const [collapsed, setCollapsed] = useState(readCollapsed)
  const [drawer, setDrawer] = useState(false)
  const [palette, setPalette] = useState(false)

  const health = useAsync<Health>(() => api.health(), [])
  const overview = useAsync<Overview>(() => api.overview(), [])

  // Keep the connection indicator honest: poll, do not assume.
  useEffect(() => {
    const timer = window.setInterval(() => health.refresh(), 20_000)
    return () => window.clearInterval(timer)
  }, [health])

  useEffect(() => {
    if (health.error instanceof ApiError) return
    if (health.data) setDrawer(false)
  }, [health.data, health.error])

  const toggleCollapse = useCallback(() => {
    setCollapsed((value) => {
      try {
        window.localStorage.setItem(COLLAPSE_KEY, value ? '0' : '1')
      } catch {
        /* ignore */
      }
      return !value
    })
  }, [])

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setPalette((open) => !open)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  useEffect(() => {
    setDrawer(false)
  }, [location.pathname])

  const counts = {
    taskCount: overview.data?.tasks.total,
    agentCount: overview.data?.agents.total,
    brokenEvidence: overview.data?.evidence.broken,
  }

  return (
    <div className="flex min-h-screen">
      {/* desktop rail */}
      <div
        className="hidden shrink-0 transition-[width] duration-120 md:block"
        style={{ width: collapsed ? 60 : 232 }}
      >
        <div className="sticky top-0 h-screen">
          <Sidebar
            collapsed={collapsed}
            onToggleCollapse={toggleCollapse}
            counts={counts}
            health={health.data}
            version={health.data?.version ?? '—'}
          />
        </div>
      </div>

      {/* mobile drawer */}
      {drawer ? (
        <div className="fixed inset-0 z-40 md:hidden" role="dialog" aria-modal="true">
          <button
            type="button"
            aria-label={t('common.close')}
            onClick={() => setDrawer(false)}
            className="absolute inset-0 bg-[rgba(4,6,9,.66)] backdrop-blur-[1px]"
          />
          <div className="absolute inset-y-0 left-0 w-[248px] animate-fade-in border-r border-line-hard bg-bg">
            <Sidebar
              collapsed={false}
              onToggleCollapse={toggleCollapse}
              counts={counts}
              health={health.data}
              version={health.data?.version ?? '—'}
              onNavigate={() => setDrawer(false)}
            />
          </div>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar
          onOpenMenu={() => setDrawer(true)}
          onOpenPalette={() => setPalette(true)}
          health={health.data}
          onRetryHealth={health.refresh}
        />
        <main className="min-w-0 flex-1 px-4 pb-16 pt-5 sm:px-6 lg:px-8">
          <div className="mx-auto w-full max-w-[1360px]">
            <CapabilityExplainer />
            {children}
          </div>
        </main>
        <footer className="shrink-0 border-t border-line px-4 py-3 sm:px-6 lg:px-8">
          <div className="mx-auto flex w-full max-w-[1360px] flex-wrap items-center gap-x-4 gap-y-1 font-mono text-[10px] text-faint">
            <span>OpenProof {health.data?.version ?? ''}</span>
            <span className="text-faint/50">·</span>
            <span>{t('app.tagline')}</span>
            <span className="ml-auto hidden sm:block">{t('common.static')}</span>
          </div>
        </footer>
      </div>

      <CommandPalette open={palette} onClose={() => setPalette(false)} />
    </div>
  )
}

