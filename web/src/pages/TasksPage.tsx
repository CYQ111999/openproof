import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Download, Search, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { DataTable, TBody, Td, Th, THead, Tr } from '@/components/ui/data'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/feedback'
import { PageHeader } from '@/components/ui/panel'
import { Button, Input, Select } from '@/components/ui/primitives'
import { ExecChip, IntegrityChip, VerdictChip } from '@/components/ui/status'
import { api } from '@/lib/api'
import { cn } from '@/lib/cn'
import { formatDateTime, formatDuration, formatRelativeShort } from '@/lib/format'
import { useAsync, useLiveEvents, useNow } from '@/lib/hooks'
import type { ExecState, IntegrityState, TaskSummary, Verdict } from '@/lib/types'

const STATES: Array<ExecState | 'all'> = ['all', 'queued', 'running', 'succeeded', 'failed', 'cancelled']
const VERDICTS: Array<Verdict | 'all' | 'none'> = ['all', 'PASS', 'WARNING', 'FAIL', 'SKIPPED', 'ERROR', 'none']
const INTEGRITY: Array<IntegrityState | 'all'> = ['all', 'ok', 'broken', 'none', 'unchecked']

function FilterSelect({
  label,
  value,
  onChange,
  options,
  render,
}: {
  label: string
  value: string
  onChange: (value: string) => void
  options: string[]
  render: (value: string) => string
}) {
  return (
    <label className="flex items-center gap-1.5">
      <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-faint">{label}</span>
      <Select value={value} onChange={(event) => onChange(event.target.value)} className="h-7 w-auto min-w-[92px]">
        {options.map((option) => (
          <option key={option} value={option}>
            {render(option)}
          </option>
        ))}
      </Select>
    </label>
  )
}

export function TasksPage() {
  const { t, i18n } = useTranslation()
  const now = useNow()
  const [rawQuery, setRawQuery] = useState('')
  const [query, setQuery] = useState('')
  const [state, setState] = useState<string>('all')
  const [verdict, setVerdict] = useState<string>('all')
  const [integrity, setIntegrity] = useState<string>('all')
  const [order, setOrder] = useState<'newest' | 'oldest'>('newest')

  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(rawQuery.trim()), 220)
    return () => window.clearTimeout(timer)
  }, [rawQuery])

  const tasks = useAsync(
    () => api.tasks({ q: query, state, verdict, limit: 300 }),
    [query, state, verdict],
  )
  useLiveEvents(() => tasks.refresh(), {}, [tasks.refresh])

  const rows = useMemo(() => {
    const items = tasks.data?.items ?? []
    const filtered = integrity === 'all'
      ? items
      : items.filter((task) => task.evidence.state === integrity)
    return order === 'newest' ? filtered : [...filtered].reverse()
  }, [tasks.data, integrity, order])

  const activeFilters = [state !== 'all', verdict !== 'all', integrity !== 'all', query !== ''].filter(Boolean).length

  const reset = () => {
    setRawQuery('')
    setQuery('')
    setState('all')
    setVerdict('all')
    setIntegrity('all')
  }

  const exportCsv = () => {
    const header = ['task_id', 'module_id', 'state', 'verdict', 'integrity', 'created_at', 'duration_ms']
    const lines = rows.map((task) => [
      task.task_id,
      task.module_id,
      task.state,
      task.verdict ?? '',
      task.evidence.state,
      task.created_at,
      task.duration_ms ?? '',
    ].join(','))
    const blob = new Blob([[header.join(','), ...lines].join('\n')], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'openproof-tasks.csv'
    link.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-5">
      <PageHeader
        kicker={t('tasks.kicker')}
        title={t('tasks.title')}
        subtitle={t('tasks.subtitle')}
        actions={
          <>
            <Button size="sm" icon={<Download size={12} />} onClick={exportCsv} disabled={rows.length === 0}>
              CSV
            </Button>
            <Button size="sm" icon={<X size={12} />} onClick={reset} disabled={activeFilters === 0}>
              {t('common.reset')}
            </Button>
          </>
        }
      />

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2.5 border-b border-line pb-3">
        <div className="relative min-w-[220px] flex-1 sm:max-w-[320px]">
          <Search size={12} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-faint" />
          <Input
            value={rawQuery}
            onChange={(event) => setRawQuery(event.target.value)}
            placeholder={t('tasks.search_placeholder')}
            className="h-7 pl-7"
          />
        </div>
        <FilterSelect
          label={t('tasks.filter_state')}
          value={state}
          onChange={setState}
          options={STATES}
          render={(value) => (value === 'all' ? t('common.all') : t(`exec.${value}`))}
        />
        <FilterSelect
          label={t('tasks.filter_verdict')}
          value={verdict}
          onChange={setVerdict}
          options={VERDICTS}
          render={(value) =>
            value === 'all' ? t('common.all') : value === 'none' ? t('status.no_verdict') : t(`status.${value}`)
          }
        />
        <FilterSelect
          label={t('tasks.filter_integrity')}
          value={integrity}
          onChange={setIntegrity}
          options={INTEGRITY}
          render={(value) => (value === 'all' ? t('common.all') : t(`integrity.${value}`))}
        />
        <div className="ml-auto flex items-center gap-1.5">
          {(['newest', 'oldest'] as const).map((option) => (
            <button
              key={option}
              type="button"
              onClick={() => setOrder(option)}
              className={cn(
                'rounded-xs px-1.5 py-1 font-mono text-[10px] uppercase tracking-[0.06em] transition-colors duration-120',
                order === option ? 'bg-surface-3 text-ink' : 'text-faint hover:text-ink-2',
              )}
            >
              {t(option === 'newest' ? 'tasks.sort_newest' : 'tasks.sort_oldest')}
            </button>
          ))}
        </div>
      </div>

      {tasks.error ? (
        <ErrorState error={tasks.error} onRetry={tasks.refresh} />
      ) : tasks.loading ? (
        <div className="space-y-2">
          {Array.from({ length: 6 }).map((_, index) => (
            <Skeleton key={index} className="h-10 w-full" />
          ))}
        </div>
      ) : rows.length === 0 ? (
        <EmptyState title={t('tasks.empty')} hint={t('tasks.empty_hint')} />
      ) : (
        <div className="panel overflow-hidden">
          <DataTable>
            <THead>
              <Th>{t('tasks.col_task')}</Th>
              <Th className="hidden sm:table-cell">{t('tasks.col_subject')}</Th>
              <Th className="hidden lg:table-cell">{t('tasks.col_module')}</Th>
              <Th width={100}>{t('tasks.col_state')}</Th>
              <Th width={96}>{t('tasks.col_verdict')}</Th>
              <Th width={112} className="hidden md:table-cell">{t('tasks.col_evidence')}</Th>
              <Th width={72} align="right" className="hidden xl:table-cell">{t('tasks.col_duration')}</Th>
              <Th width={112} align="right" className="hidden sm:table-cell">{t('tasks.col_created')}</Th>
            </THead>
            <TBody>
              {rows.map((task: TaskSummary) => (
                <Tr key={task.task_id}>
                  <Td>
                    <Link to={`/tasks/${task.task_id}`} className="group block min-w-0">
                      <span className="block truncate font-mono text-[11.5px] text-ink-2 group-hover:text-accent">
                        {task.task_id}
                      </span>
                      <span className="mt-0.5 block truncate font-mono text-[10px] text-faint lg:hidden">
                        {task.module_id}
                      </span>
                      {task.corrupt ? (
                        <span className="mt-0.5 block text-[10px] text-fail">{t('tasks.corrupt')}</span>
                      ) : null}
                    </Link>
                  </Td>
                  <Td className="hidden sm:table-cell">
                    <span className="block truncate text-[11.5px] text-muted">{task.subject_label}</span>
                  </Td>
                  <Td className="hidden lg:table-cell">
                    <span className="block truncate font-mono text-[10.5px] text-faint">{task.module_id}</span>
                  </Td>
                  <Td><ExecChip state={task.state} /></Td>
                  <Td><VerdictChip verdict={task.verdict} /></Td>
                  <Td className="hidden md:table-cell"><IntegrityChip state={task.evidence.state} /></Td>
                  <Td align="right" mono className="hidden xl:table-cell text-faint">
                    {formatDuration(task.duration_ms)}
                  </Td>
                  <Td align="right" mono className="hidden text-faint sm:table-cell">
                    <span title={formatDateTime(task.created_at, i18n.language)}>
                      {formatRelativeShort(task.created_at, i18n.language, now)}
                    </span>
                  </Td>
                </Tr>
              ))}
            </TBody>
          </DataTable>
          <div className="flex items-center justify-between border-t border-line px-3 py-2 font-mono text-[10px] text-faint">
            <span>{t('common.showing', { shown: rows.length, total: tasks.data?.total_before_limit ?? rows.length })}</span>
            <span>{t('common.static')}</span>
          </div>
        </div>
      )}
    </div>
  )
}
