import { NavLink } from 'react-router-dom'
import { ChevronsLeft, ChevronsRight, Settings2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { BrandMark } from './BrandMark'
import { NAV } from './nav'
import { cn } from '@/lib/cn'
import type { Health } from '@/lib/types'

export interface NavCounts {
  taskCount?: number
  agentCount?: number
  brokenEvidence?: number
}

interface SidebarProps {
  collapsed: boolean
  onToggleCollapse: () => void
  counts: NavCounts
  health: Health | null
  version: string
  className?: string
  onNavigate?: () => void
}

function Badge({ value, alert }: { value: number; alert?: boolean }) {
  if (!value) return null
  return (
    <span
      className={cn(
        'ml-auto font-mono text-[10px] tabular-nums',
        alert ? 'text-fail' : 'text-faint',
      )}
    >
      {value}
    </span>
  )
}

export function Sidebar({
  collapsed,
  onToggleCollapse,
  counts,
  health,
  version,
  className,
  onNavigate,
}: SidebarProps) {
  const { t } = useTranslation()
  const connected = Boolean(health?.ok)

  const metaFor = (meta?: 'taskCount' | 'agentCount' | 'brokenEvidence') => {
    if (!meta) return null
    if (meta === 'taskCount') return <Badge value={counts.taskCount ?? 0} />
    if (meta === 'agentCount') return <Badge value={counts.agentCount ?? 0} />
    return <Badge value={counts.brokenEvidence ?? 0} alert />
  }

  return (
    <aside
      className={cn(
        'flex h-full min-h-0 flex-col border-r border-line bg-surface/70 backdrop-blur-[2px]',
        className,
      )}
    >
      {/* brand */}
      <div
        className={cn(
          'flex h-[52px] shrink-0 items-center border-b border-line',
          collapsed ? 'justify-center px-0' : 'gap-2.5 px-4',
        )}
      >
        <NavLink
          to="/"
          onClick={onNavigate}
          className="flex items-center gap-2.5 text-accent"
          title="OpenProof"
        >
          <BrandMark size={19} />
          {!collapsed ? (
            <span className="flex min-w-0 flex-col leading-none">
              <span className="font-mono text-[12.5px] tracking-[0.16em] text-ink">OPENPROOF</span>
              <span className="mt-1 truncate font-mono text-[9px] uppercase tracking-[0.14em] text-faint">
                {t('app.product')}
              </span>
            </span>
          ) : null}
        </NavLink>
      </div>

      {/* nav */}
      <nav className="scroll-area flex-1 px-2 py-3">
        {NAV.map((group) => (
          <div key={group.key} className="mb-4 last:mb-0">
            {!collapsed ? (
              <div className="mb-1.5 px-2 font-mono text-[9px] uppercase tracking-[0.16em] text-faint/80">
                {t(`nav.${group.key}`)}
              </div>
            ) : (
              <div className="mx-2 mb-2 h-px bg-line" />
            )}
            <ul className="space-y-[1px]">
              {group.items.map((item) => {
                const Icon = item.icon
                return (
                  <li key={item.to}>
                    <NavLink
                      to={item.to}
                      end={item.to === '/'}
                      onClick={onNavigate}
                      title={collapsed ? t(`nav.${item.key}`) : undefined}
                      className={({ isActive }) =>
                        cn(
                          'group relative flex h-[30px] items-center rounded-sm text-[12.5px] transition-colors duration-120',
                          collapsed ? 'justify-center px-0' : 'gap-2.5 px-2',
                          isActive
                            ? 'bg-surface-3 text-ink'
                            : 'text-muted hover:bg-surface-2 hover:text-ink-2',
                        )
                      }
                    >
                      {({ isActive }) => (
                        <>
                          <span
                            className={cn(
                              'absolute left-0 top-1/2 h-3.5 w-[2px] -translate-y-1/2 rounded-r-xs bg-accent transition-opacity duration-120',
                              isActive ? 'opacity-100' : 'opacity-0',
                            )}
                          />
                          <Icon
                            size={15}
                            strokeWidth={1.6}
                            className={cn('shrink-0', isActive ? 'text-accent' : 'text-muted group-hover:text-ink-2')}
                            aria-hidden
                          />
                          {!collapsed ? (
                            <>
                              <span className="truncate">{t(`nav.${item.key}`)}</span>
                              {metaFor(item.meta)}
                            </>
                          ) : null}
                        </>
                      )}
                    </NavLink>
                  </li>
                )
              })}
            </ul>
          </div>
        ))}
      </nav>

      {/* footer */}
      <div className={cn('shrink-0 border-t border-line p-2', collapsed && 'px-1')}>
        <NavLink
          to="/settings"
          onClick={onNavigate}
          title={collapsed ? t('nav.settings') : undefined}
          className={({ isActive }) =>
            cn(
              'flex h-[28px] items-center rounded-sm text-[12px] transition-colors duration-120',
              collapsed ? 'justify-center' : 'gap-2.5 px-2',
              isActive ? 'bg-surface-3 text-ink' : 'text-muted hover:bg-surface-2 hover:text-ink-2',
            )
          }
        >
          <Settings2 size={15} strokeWidth={1.6} className="text-muted" aria-hidden />
          {!collapsed ? <span>{t('nav.settings')}</span> : null}
        </NavLink>

        <div
          className={cn(
            'mt-1 flex items-center gap-2 rounded-sm px-2 py-1.5',
            collapsed && 'justify-center px-0',
          )}
          title={
            connected
              ? `${health?.version} · ${health?.python}`
              : t('common.offline_title')
          }
        >
          <span
            className={cn(
              'h-[6px] w-[6px] shrink-0 rounded-full',
              connected ? 'bg-pass' : 'bg-fail',
            )}
          />
          {!collapsed ? (
            <span className="flex min-w-0 flex-col leading-tight">
              <span className="truncate font-mono text-[10px] text-muted">
                {connected ? t('settings.connected') : t('common.offline_title')}
              </span>
              <span className="mt-0.5 truncate font-mono text-[9px] text-faint">
                v{version}
              </span>
            </span>
          ) : null}
        </div>

        <button
          type="button"
          onClick={onToggleCollapse}
          className={cn(
            'mt-1 hidden h-[26px] w-full items-center rounded-sm text-faint transition-colors duration-120 hover:bg-surface-2 hover:text-ink-2 md:flex',
            collapsed ? 'justify-center' : 'gap-2 px-2',
          )}
          title={collapsed ? t('nav.expand') : t('nav.collapse')}
          aria-label={collapsed ? t('nav.expand') : t('nav.collapse')}
        >
          {collapsed ? <ChevronsRight size={13} /> : <ChevronsLeft size={13} />}
          {!collapsed ? <span className="text-[11px]">{t('nav.collapse')}</span> : null}
        </button>
      </div>
    </aside>
  )
}
