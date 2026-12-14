import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowUpRight, Search } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Spectrum } from '@/components/ui/charts'
import { DataTable, TBody, Td, Th, THead, Tr } from '@/components/ui/data'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/feedback'
import { PageHeader, Panel, Reading } from '@/components/ui/panel'
import { Input, Select } from '@/components/ui/primitives'
import { CountPill, VerdictChip } from '@/components/ui/status'
import { api } from '@/lib/api'
import { cn } from '@/lib/cn'
import { formatRelativeShort } from '@/lib/format'
import { useAsync, useLiveEvents, useNow } from '@/lib/hooks'
import type { Verdict } from '@/lib/types'

const STATUSES: Array<Verdict | 'all'> = ['all', 'FAIL', 'WARNING', 'ERROR', 'SKIPPED', 'PASS']

export function VerificationPage() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const now = useNow()
  const checks = useAsync(() => api.checks(), [])
  useLiveEvents(() => checks.refresh(), {}, [checks.refresh])
  const [status, setStatus] = useState<string>('all')
  const [query, setQuery] = useState('')

  const rows = useMemo(() => {
    const items = checks.data?.checks ?? []
    const needle = query.trim().toLowerCase()
    return items.filter((row) => {
      if (status !== 'all' && row.status !== status) return false
      if (!needle) return true
      return (
        row.title.toLowerCase().includes(needle) ||
        row.key.toLowerCase().includes(needle) ||
        row.task_id.toLowerCase().includes(needle) ||
        row.summary.toLowerCase().includes(needle)
      )
    })
  }, [checks.data, status, query])

  if (checks.error) return <ErrorState error={checks.error} onRetry={checks.refresh} />

  const totals = checks.data?.totals
  const total = totals?.total ?? 0

  return (
    <div className="space-y-5">
      <PageHeader
        kicker={t('verification.kicker')}
        title={t('verification.title')}
        subtitle={t('verification.subtitle')}
      />

      <Panel flush>
        <div className="grid grid-cols-2 divide-line sm:grid-cols-4 sm:divide-x">
          <Reading label={t('verification.total_checks')} value={total} />
          <Reading label={t('verification.failing')} value={totals?.FAIL ?? 0} tone="text-fail" />
          <Reading label={t('verification.warning')} value={totals?.WARNING ?? 0} tone="text-warn" />
          <Reading label={t('verification.skipped')} value={totals?.SKIPPED ?? 0} tone="text-skip" />
        </div>
        <div className="border-t border-line px-4 py-3">
          <Spectrum
            segments={[
              { tone: 'pass', value: totals?.PASS ?? 0, label: t('status.PASS') },
              { tone: 'fail', value: totals?.FAIL ?? 0, label: t('status.FAIL') },
              { tone: 'warn', value: totals?.WARNING ?? 0, label: t('status.WARNING') },
              { tone: 'error', value: totals?.ERROR ?? 0, label: t('status.ERROR') },
              { tone: 'skip', value: totals?.SKIPPED ?? 0, label: t('status.SKIPPED') },
            ]}
          />
        </div>
      </Panel>

      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line pb-3">
        <div className="relative min-w-[200px] flex-1 sm:max-w-[300px]">
          <Search size={12} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-faint" />
          <Input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={t('verification.col_check')}
            className="h-7 pl-7"
          />
        </div>
        <label className="flex items-center gap-1.5">
          <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-faint">
            {t('verification.filter_status')}
          </span>
          <Select value={status} onChange={(event) => setStatus(event.target.value)} className="h-7 w-auto">
            {STATUSES.map((option) => (
              <option key={option} value={option}>
                {option === 'all' ? t('common.all') : t(`status.${option}`)}
              </option>
            ))}
          </Select>
        </label>
        <span className="ml-auto font-mono text-[10px] text-faint">
          {t('common.showing', { shown: rows.length, total })}
        </span>
      </div>

      {checks.loading ? (
        <div className="space-y-2">
          {Array.from({ length: 8 }).map((_, index) => (
            <Skeleton key={index} className="h-9 w-full" />
          ))}
        </div>
      ) : rows.length === 0 ? (
        <EmptyState title={t('verification.empty')} hint={t('verification.empty_hint')} />
      ) : (
        <div className="panel overflow-hidden">
          <DataTable>
            <THead>
              <Th>{t('verification.col_check')}</Th>
              <Th width={104}>{t('verification.col_status')}</Th>
              <Th width={80} align="right">{t('verification.col_findings')}</Th>
              <Th>{t('verification.col_summary')}</Th>
              <Th width={170} className="hidden lg:table-cell">{t('verification.col_task')}</Th>
              <Th width={40} />
            </THead>
            <TBody>
              {rows.map((row) => (
                <Tr
                  key={`${row.task_id}:${row.key}`}
                  onClick={() => navigate(`/tasks/${row.task_id}`)}
                >
                  <Td>
                    <div className="min-w-0">
                      <div className="truncate text-[12px] text-ink-2">{row.title || row.key}</div>
                      <div className="truncate font-mono text-[10px] text-faint">{row.key}</div>
                    </div>
                  </Td>
                  <Td><VerdictChip verdict={row.status} /></Td>
                  <Td align="right">
                    {row.count > 0 ? (
                      <CountPill value={row.count} tone={row.status === 'PASS' ? 'neutral' : 'fail'} />
                    ) : (
                      <span className="font-mono text-[10px] text-faint">0</span>
                    )}
                  </Td>
                  <Td className="max-w-[300px]">
                    <span className="line-clamp-1 text-[11px] text-faint">
                      {row.summary || <span className="text-faint/60">{t('verification.no_findings_in_row')}</span>}
                    </span>
                  </Td>
                  <Td className="hidden lg:table-cell">
                    <div className="min-w-0">
                      <div className="truncate font-mono text-[10.5px] text-muted">{row.task_id}</div>
                      <div className="font-mono text-[9.5px] text-faint">
                        {formatRelativeShort(row.created_at, i18n.language, now)}
                      </div>
                    </div>
                  </Td>
                  <Td align="right">
                    <ArrowUpRight size={12} className={cn('text-faint/50')} aria-hidden />
                  </Td>
                </Tr>
              ))}
            </TBody>
          </DataTable>
        </div>
      )}
    </div>
  )
}
