import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Copy, FileSearch, Hash, Search, ShieldAlert } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Ring, Spectrum } from '@/components/ui/charts'
import { DataTable, TBody, Td, Th, THead, Tr } from '@/components/ui/data'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/feedback'
import { PageHeader, Panel, Reading } from '@/components/ui/panel'
import { Button, Input, Select } from '@/components/ui/primitives'
import { IntegrityChip } from '@/components/ui/status'
import { api } from '@/lib/api'
import { cn } from '@/lib/cn'
import { formatBytes, formatDateTime } from '@/lib/format'
import { useAsync, useLiveEvents } from '@/lib/hooks'
import type { EvidenceFile } from '@/lib/types'

type Row = EvidenceFile & { task_id: string; module_id: string; task_state: string }

function Preview({ evidenceId }: { evidenceId: string }) {
  const { t, i18n } = useTranslation()
  const [copied, setCopied] = useState(false)
  const preview = useAsync(() => api.evidencePreview(evidenceId), [evidenceId])

  if (preview.loading) {
    return (
      <div className="space-y-2 p-4">
        <Skeleton className="h-3 w-1/3" />
        <Skeleton className="h-24 w-full" />
      </div>
    )
  }

  if (preview.error) {
    return <ErrorState error={preview.error} onRetry={preview.refresh} className="p-4" />
  }

  const data = preview.data!
  const copy = () => {
    void navigator.clipboard?.writeText(data.content).then(() => {
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1400)
    })
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="border-b border-line px-3.5 py-2.5">
        <div className="flex items-center justify-between gap-2">
          <span className="truncate font-mono text-[11px] text-ink-2">{data.evidence_id}</span>
          <Button size="sm" variant="ghost" icon={<Copy size={11} />} onClick={copy}>
            {copied ? t('common.copied') : t('common.copy')}
          </Button>
        </div>
        <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[10px] text-faint">
          <span className="truncate">{data.path}</span>
          <span>·</span>
          <span>{formatBytes(data.bytes, i18n.language)}</span>
          <span>·</span>
          <span>{data.type}</span>
        </div>
        <Link
          to={`/tasks/${data.task_id}`}
          className="mt-1 inline-block font-mono text-[10px] text-muted underline decoration-line-hard underline-offset-2 hover:text-accent"
        >
          {data.task_id}
        </Link>
      </div>

      {data.truncated ? (
        <div className="border-b border-[rgba(244,189,80,.24)] bg-[rgba(244,189,80,.06)] px-3.5 py-1.5 text-[10.5px] text-warn">
          {t('artifacts.truncated')}
        </div>
      ) : null}
      {data.binary ? (
        <div className="border-b border-line px-3.5 py-1.5 text-[10.5px] text-faint">{t('artifacts.binary')}</div>
      ) : null}

      <pre className="scroll-area min-h-[240px] flex-1 bg-surface-2/40 p-3 font-mono text-[10.5px] leading-[1.7] text-ink-2">
        {data.content}
      </pre>
    </div>
  )
}

export function EvidencePage() {
  const { t, i18n } = useTranslation()
  const evidence = useAsync(() => api.evidence(), [])
  useLiveEvents(() => evidence.refresh(), {}, [evidence.refresh])
  const [selected, setSelected] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [integrity, setIntegrity] = useState('all')

  const rows = useMemo<Row[]>(() => {
    const items = (evidence.data?.items ?? []) as Row[]
    const needle = query.trim().toLowerCase()
    return items.filter((item) => {
      if (integrity !== 'all' && item.integrity !== integrity) return false
      if (!needle) return true
      return (
        item.evidence_id.toLowerCase().includes(needle) ||
        item.path.toLowerCase().includes(needle) ||
        item.task_id.toLowerCase().includes(needle)
      )
    })
  }, [evidence.data, query, integrity])

  if (evidence.error) return <ErrorState error={evidence.error} onRetry={evidence.refresh} />

  const totals = evidence.data?.totals
  const active = selected ?? rows[0]?.evidence_id ?? null

  return (
    <div className="space-y-5">
      <PageHeader
        kicker={t('evidence.kicker')}
        title={t('evidence.title')}
        subtitle={t('evidence.subtitle')}
        actions={
          <span className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.08em] text-faint">
            <Hash size={11} aria-hidden />
            {t('evidence.hash')}
          </span>
        }
      />

      {totals && totals.broken > 0 ? (
        <div className="flex items-start gap-2.5 rounded-sm border border-[rgba(255,107,116,.32)] bg-[rgba(255,107,116,.07)] px-3.5 py-2.5">
          <ShieldAlert size={14} className="mt-0.5 shrink-0 text-fail" aria-hidden />
          <p className="text-[12px] leading-relaxed text-ink-2">
            {t('evidence.broken_banner', { count: totals.broken })}
          </p>
        </div>
      ) : null}

      <Panel flush>
        <div className="grid grid-cols-2 divide-line lg:grid-cols-[repeat(3,minmax(0,1fr))_auto] lg:divide-x">
          <Reading label={t('evidence.total')} value={totals?.total ?? 0} />
          <Reading label={t('evidence.verified')} value={totals?.verified ?? 0} tone="text-pass" />
          <Reading
            label={t('evidence.broken')}
            value={totals?.broken ?? 0}
            tone={totals?.broken ? 'text-fail' : undefined}
          />
          <div className="flex items-center gap-3 px-4 py-3">
            <Ring
              value={totals?.verified ?? 0}
              max={Math.max(1, totals?.total ?? 1)}
              size={40}
              stroke={3}
              tone={totals?.broken ? 'fail' : 'pass'}
            />
            <span className="font-mono text-[10px] text-faint">{formatBytes(totals?.bytes ?? 0, i18n.language)}</span>
          </div>
        </div>
        <div className="border-t border-line px-4 py-3">
          <Spectrum
            segments={[
              { tone: 'pass', value: totals?.verified ?? 0 },
              { tone: 'fail', value: totals?.broken ?? 0 },
            ]}
          />
        </div>
      </Panel>

      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line pb-3">
        <div className="relative min-w-[200px] flex-1 sm:max-w-[320px]">
          <Search size={12} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-faint" />
          <Input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={t('evidence.search_placeholder')}
            className="h-7 pl-7"
          />
        </div>
        <Select value={integrity} onChange={(event) => setIntegrity(event.target.value)} className="h-7 w-auto">
          <option value="all">{t('common.all')}</option>
          <option value="ok">{t('integrity.ok')}</option>
          <option value="broken">{t('integrity.broken')}</option>
        </Select>
        <span className="ml-auto font-mono text-[10px] text-faint">
          {t('common.showing', { shown: rows.length, total: totals?.total ?? 0 })}
        </span>
      </div>

      {evidence.loading ? (
        <Skeleton className="h-64 w-full" />
      ) : rows.length === 0 ? (
        <EmptyState
          title={t('evidence.empty')}
          hint={t('evidence.empty_hint')}
          icon={<FileSearch size={20} strokeWidth={1.3} />}
        />
      ) : (
        <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,440px)]">
          <div className="panel overflow-hidden">
            <DataTable>
              <THead>
                <Th>{t('evidence.col_id')}</Th>
                <Th className="hidden sm:table-cell">{t('evidence.col_path')}</Th>
                <Th width={80}>{t('evidence.col_type')}</Th>
                <Th width={84} align="right" className="hidden lg:table-cell">{t('evidence.col_size')}</Th>
                <Th width={104}>{t('evidence.col_integrity')}</Th>
              </THead>
              <TBody>
                {rows.map((row) => (
                  <Tr
                    key={`${row.task_id}:${row.evidence_id}`}
                    onClick={() => setSelected(row.evidence_id)}
                    selected={active === row.evidence_id}
                  >
                    <Td>
                      <div className="min-w-0">
                        <div className="whitespace-nowrap font-mono text-[11px] text-ink-2">{row.evidence_id}</div>
                        <div className="truncate font-mono text-[9.5px] text-faint">{row.task_id}</div>
                      </div>
                    </Td>
                    <Td className="hidden max-w-[220px] sm:table-cell">
                      <span className="block truncate font-mono text-[10.5px] text-faint">{row.path}</span>
                    </Td>
                    <Td mono muted>{row.type}</Td>
                    <Td mono align="right" muted className="hidden lg:table-cell">
                      {formatBytes(row.size_bytes, i18n.language)}
                    </Td>
                    <Td>
                      <IntegrityChip state={row.integrity === 'ok' ? 'ok' : 'broken'} />
                    </Td>
                  </Tr>
                ))}
              </TBody>
            </DataTable>
          </div>

          <div className="panel min-h-[320px] overflow-hidden">
            {active ? (
              <Preview evidenceId={active} />
            ) : (
              <EmptyState compact title={t('evidence.preview_hint')} />
            )}
          </div>
        </div>
      )}

      {rows.length > 0 ? (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-line pt-3 font-mono text-[10px] text-faint">
          <span>
            {t('evidence.col_created')} · {formatDateTime(rows[0].created_at, i18n.language)}
          </span>
          <span className={cn('ml-auto', totals?.broken ? 'text-fail' : 'text-pass')}>
            {totals?.broken ? t('evidence.broken_note') : t('evidence.verified_note')}
          </span>
        </div>
      ) : null}
    </div>
  )
}
