import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  ExternalLink,
  OctagonX,
  FileText,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Meter } from '@/components/ui/charts'
import { Code, DataTable, Field, TBody, Td, Th, THead, Tr } from '@/components/ui/data'
import { EmptyState, ErrorState, LoadingLine } from '@/components/ui/feedback'
import { PageHeader, Panel } from '@/components/ui/panel'
import { Button, Separator } from '@/components/ui/primitives'
import { Tabs } from '@/components/ui/tabs'
import {
  CountPill,
  ExecChip,
  IntegrityChip,
  VerdictChip,
} from '@/components/ui/status'
import { api } from '@/lib/api'
import { cn } from '@/lib/cn'
import { formatBytes, formatDateTime, formatDuration, formatTime } from '@/lib/format'
import { useAsync, useLiveEvents } from '@/lib/hooks'
import { TONE_CLASS, integrityTone, verdictTone } from '@/lib/tone'
import type { CheckRow, TaskControl, TaskDetail } from '@/lib/types'

type TabId = 'overview' | 'checks' | 'evidence' | 'events' | 'report'

function VerdictHero({ task }: { task: TaskDetail }) {
  const { t, i18n } = useTranslation()
  const verdict = task.verdict
  const tone = verdictTone(verdict)
  const noVerdict = !verdict
  const headline = noVerdict
    ? t('status.no_verdict')
    : t(`status.${verdict}`)
  const note = noVerdict
    ? t('status.ERROR_hint')
    : t(`status.${verdict}_hint`)

  const checksTotal = task.rows.length
  const checksPassed = task.rows.filter((row) => row.status === 'PASS').length
  const findings = task.rows.reduce((sum, row) => sum + (row.status === 'PASS' ? 0 : row.count), 0)

  return (
    <section className={cn('panel overflow-hidden', noVerdict && 'border-[rgba(255,107,116,.28)]')}>
      <div className="grid md:grid-cols-[minmax(0,1.15fr)_repeat(3,minmax(0,1fr))]">
        <div className="border-b border-line p-4 md:border-b-0 md:border-r">
          <div className="label mb-2">{t('signals.verdict')}</div>
          <div className={cn('text-[30px] leading-none tracking-[-0.02em]', TONE_CLASS[tone].text)}>
            {headline}
          </div>
          {!noVerdict ? (
            <div className="mt-1.5 font-mono text-[10px] uppercase tracking-[0.1em] text-faint">{verdict}</div>
          ) : null}
          <p className="mt-2.5 max-w-[36ch] text-[11.5px] leading-relaxed text-muted">{note}</p>
          <div className="mt-3 flex items-center gap-2 font-mono text-[10px] text-faint">
            <span>exit</span>
            <span className={cn('tabular-nums', (task.verdict_code ?? 0) > 0 ? 'text-warn' : 'text-ink-2')}>
              {task.verdict_code ?? '—'}
            </span>
            {task.timed_out ? <span className="text-fail">{t('tasks.timed_out')}</span> : null}
          </div>
        </div>

        <div className="border-b border-line p-4 md:border-b-0 md:border-r">
          <div className="label mb-2">{t('signals.execution')}</div>
          <ExecChip state={task.state} />
          <div className="mt-3 space-y-1 font-mono text-[10px] text-faint">
            <div>{formatDuration(task.duration_ms)}</div>
            <div>{formatDateTime(task.created_at, i18n.language)}</div>
          </div>
        </div>

        <div className="border-b border-line p-4 md:border-b-0 md:border-r">
          <div className="label mb-2">{t('signals.integrity')}</div>
          <IntegrityChip state={task.evidence.state} />
          <div className="mt-3 space-y-1 font-mono text-[10px] text-faint">
            <div>
              {task.evidence.verified} / {task.evidence.total} {t('evidence.verified')}
            </div>
            {task.evidence.broken > 0 ? (
              <div className="text-fail">
                {task.evidence.broken} {t('integrity.broken')}
              </div>
            ) : null}
          </div>
        </div>

        <div className="p-4">
          <div className="label mb-2">{t('tasks.checks')}</div>
          <div className="flex items-baseline gap-1">
            <span className="font-mono text-[24px] leading-none tabular-nums text-ink">{checksPassed}</span>
            <span className="font-mono text-[11px] text-faint">/ {checksTotal}</span>
          </div>
          <div className="mt-2.5">
            <Meter
              value={checksPassed}
              max={Math.max(1, checksTotal)}
              tone={checksTotal === 0 ? 'skip' : checksPassed === checksTotal ? 'pass' : 'warn'}
            />
          </div>
          <div className="mt-2 font-mono text-[10px] text-faint">
            {findings > 0 ? t('tasks.findings', { count: findings }) : t('tasks.no_findings')}
          </div>
        </div>
      </div>
    </section>
  )
}

function CheckList({ rows }: { rows: CheckRow[] }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState<Record<string, boolean>>(() => {
    const initial: Record<string, boolean> = {}
    for (const row of rows) {
      if (row.status === 'FAIL' || row.status === 'ERROR') initial[row.key] = true
    }
    return initial
  })

  if (rows.length === 0) {
    return <EmptyState compact title={t('tasks.checks_empty')} />
  }

  return (
    <ul className="divide-y divide-line-soft">
      {rows.map((row) => {
        const expanded = Boolean(open[row.key])
        const hasItems = row.items.length > 0
        const tone = verdictTone(row.status)
        return (
          <li key={row.key}>
            <button
              type="button"
              onClick={() => hasItems && setOpen((state) => ({ ...state, [row.key]: !expanded }))}
              className={cn(
                'flex w-full items-center gap-3 px-3.5 py-2.5 text-left transition-colors duration-120',
                hasItems && 'hover:bg-surface-2',
                !hasItems && 'cursor-default',
              )}
            >
              <span className={cn('h-1.5 w-1.5 shrink-0 rounded-full', TONE_CLASS[tone].dot)} />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[12.5px] text-ink-2">{row.title || row.key}</span>
                <span className="mt-0.5 block truncate font-mono text-[10px] text-faint">{row.key}</span>
              </span>
              {row.summary ? (
                <span className="hidden max-w-[38ch] truncate text-[11px] text-muted lg:block">{row.summary}</span>
              ) : null}
              {row.count > 0 ? <CountPill value={row.count} tone={tone} /> : null}
              <VerdictChip verdict={row.status} />
            </button>
            {expanded && hasItems ? (
              <ul className="space-y-1 border-t border-line-soft bg-surface-2/40 px-4 py-2">
                {row.items.map((item, index) => (
                  <li key={index} className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-[11.5px]">
                    <span className="font-mono text-[9.5px] uppercase tracking-[0.06em] text-faint">
                      {item.severity}
                    </span>
                    <span className="min-w-0 flex-1 text-ink-2">{item.message}</span>
                    {item.file ? (
                      <span className="font-mono text-[10px] text-faint">
                        {item.file}
                        {item.line ? `:${item.line}` : ''}
                      </span>
                    ) : null}
                  </li>
                ))}
              </ul>
            ) : null}
          </li>
        )
      })}
    </ul>
  )
}

function Timeline({ task }: { task: TaskDetail }) {
  const { t, i18n } = useTranslation()
  if (task.events.length === 0) {
    return <EmptyState compact title={t('tasks.events_empty')} />
  }
  return (
    <ol className="relative ml-3.5 border-l border-line pl-4">
      {task.events.map((event) => (
        <li key={`${event.seq}-${event.at}`} className="relative py-1.5">
          <span
            className={cn(
              'absolute -left-[21px] top-[9px] h-[5px] w-[5px] rounded-full border border-bg',
              event.level === 'error'
                ? 'bg-fail'
                : event.level === 'warning'
                  ? 'bg-warn'
                  : 'bg-line-hard',
            )}
          />
          <div className="flex flex-wrap items-baseline gap-x-2.5">
            <span className="font-mono text-[9.5px] tabular-nums text-faint">
              {formatTime(event.at, i18n.language)}
            </span>
            <span className="font-mono text-[10px] uppercase tracking-[0.06em] text-muted">{event.type}</span>
            {event.summary ? (
              <span className="min-w-0 flex-1 text-[11.5px] text-faint">{event.summary}</span>
            ) : null}
          </div>
        </li>
      ))}
    </ol>
  )
}

export function TaskDetailPage() {
  const { taskId } = useParams<{ taskId: string }>()
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const [tab, setTab] = useState<TabId>('overview')
  const task = useAsync<TaskDetail>(() => api.task(taskId!), [taskId])
  const control = useAsync<TaskControl>(() => api.taskControl(taskId!), [taskId])
  const [cancelBusy, setCancelBusy] = useState(false)
  const [cancelNote, setCancelNote] = useState('')

  const refreshAll = () => {
    task.refresh()
    control.refresh()
  }
  useLiveEvents((event) => {
    if (event.task_id === taskId) refreshAll()
  }, { task_id: taskId }, [taskId, task.refresh, control.refresh])

  const onCancel = async () => {
    setCancelBusy(true)
    setCancelNote('')
    try {
      await api.cancelTask(taskId!)
      refreshAll()
    } catch (error) {
      setCancelNote(error instanceof Error ? error.message : String(error))
    } finally {
      setCancelBusy(false)
    }
  }

  const tabs = useMemo(
    () => [
      { id: 'overview' as const, label: t('tasks.tab_overview') },
      { id: 'checks' as const, label: t('tasks.tab_checks'), count: task.data?.rows.length },
      { id: 'evidence' as const, label: t('tasks.tab_evidence'), count: task.data?.evidence_files.length },
      { id: 'events' as const, label: t('tasks.tab_events'), count: task.data?.events.length },
      { id: 'report' as const, label: t('tasks.tab_report') },
    ],
    [t, task.data],
  )

  if (task.loading) {
    return (
      <div className="space-y-4">
        <LoadingLine />
      </div>
    )
  }

  if (task.error) {
    if (task.error.status === 404) {
      return (
        <div className="space-y-4">
          <PageHeader kicker={t('tasks.detail_kicker')} title={t('tasks.not_found')} subtitle={t('tasks.not_found_hint')} />
          <Button size="sm" icon={<ArrowLeft size={12} />} onClick={() => navigate('/tasks')}>
            {t('nav.tasks')}
          </Button>
        </div>
      )
    }
    return <ErrorState error={task.error} onRetry={task.refresh} />
  }

  const data = task.data!
  const evidenceTone = integrityTone(data.evidence.state)

  return (
    <div className="space-y-5">
      <PageHeader
        kicker={t('tasks.detail_kicker')}
        title={data.task_id}
        subtitle={`${data.module_id}${data.module_version ? ' · v' + data.module_version : ''} · ${data.capability}`}
        badge={
          <span className="flex items-center gap-1.5">
            <ExecChip state={data.state} />
            <VerdictChip verdict={data.verdict} />
            <IntegrityChip state={data.evidence.state} />
          </span>
        }
        actions={
          <>
            <Button size="sm" icon={<RefreshCw size={12} />} onClick={refreshAll} loading={task.refreshing}>
              {t('common.refresh')}
            </Button>
            {control.data && !control.data.terminal && control.data.cancel_supported ? (
              <Button size="sm" variant="danger" icon={<OctagonX size={12} />}
                      onClick={() => void onCancel()} loading={cancelBusy}
                      data-testid="cancel-task">
                {control.data.cancel_requested ? t('tasks.cancel_requested') : t('tasks.cancel')}
              </Button>
            ) : null}
            <Link to={`/reports/${data.task_id}`}>
              <Button size="sm" variant="primary" icon={<FileText size={12} />}>
                {t('tasks.report')}
              </Button>
            </Link>
          </>
        }
      />

      {cancelNote ? (
        <div className="rounded-sm border border-[rgba(255,107,116,.32)] bg-[rgba(255,107,116,.07)] px-3.5 py-2.5 text-[12px] text-fail"
             data-testid="cancel-error">{cancelNote}</div>
      ) : null}
      {control.data?.cancel_requested && !control.data.terminal ? (
        <div className="rounded-sm border border-line bg-surface-2 px-3.5 py-2.5 text-[12px] text-muted"
             data-testid="cancel-pending">{t('tasks.cancel_pending')}</div>
      ) : null}

      {data.evidence.state === 'broken' ? (
        <div className="flex items-start gap-2.5 rounded-sm border border-[rgba(255,107,116,.32)] bg-[rgba(255,107,116,.07)] px-3.5 py-2.5">
          <ShieldAlert size={14} className="mt-0.5 shrink-0 text-fail" aria-hidden />
          <p className="text-[12px] leading-relaxed text-ink-2">{t('integrity.broken_hint')}</p>
        </div>
      ) : data.evidence.state === 'ok' ? (
        <div className="flex items-start gap-2.5 rounded-sm border border-line bg-surface-2 px-3.5 py-2.5">
          <ShieldCheck size={14} className="mt-0.5 shrink-0 text-pass" aria-hidden />
          <p className="text-[12px] leading-relaxed text-muted">{t('integrity.ok_hint')}</p>
        </div>
      ) : null}

      <VerdictHero task={data} />

      <Tabs items={tabs} value={tab} onChange={setTab} />

      {tab === 'overview' ? (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
          <Panel title={t('tasks.summary')}>
            <div className="grid gap-x-6 gap-y-4 sm:grid-cols-2">
              <Field label={t('tasks.subject')} mono>
                {data.subject_label}
                <span className="ml-2 text-faint">({data.subject_kind})</span>
              </Field>
              <Field label={t('tasks.module_version')} mono>{data.module_version || '—'}</Field>
              <Field label={t('tasks.duration')} mono>{formatDuration(data.duration_ms)}</Field>
              <Field label={t('tasks.exit_code')} mono>{data.verdict_code ?? '—'}</Field>
              <Field label={t('tasks.workspace')} mono>
                <Code>{data.workspace}</Code>
              </Field>
              <Field label={t('tasks.parent')} mono>
                {data.parent_task_id ? (
                  <Link to={`/tasks/${data.parent_task_id}`} className="link-quiet font-mono text-[11px]">
                    {data.parent_task_id}
                  </Link>
                ) : '—'}
              </Field>
              <Field label={t('tasks.col_created')} mono>{formatDateTime(data.created_at, i18n.language)}</Field>
              <Field label={t('tasks.transport')} mono>{data.transport ?? '—'}</Field>
            </div>

            {data.notes.length > 0 ? (
              <>
                <Separator className="my-4" />
                <div>
                  <div className="label mb-1.5">{t('tasks.notes')}</div>
                  <ul className="space-y-1">
                    {data.notes.map((note, index) => (
                      <li key={index} className="text-[11.5px] leading-relaxed text-muted">— {note}</li>
                    ))}
                  </ul>
                </div>
              </>
            ) : null}

            {Object.keys(data.metrics).length > 0 ? (
              <>
                <Separator className="my-4" />
                <div>
                  <div className="label mb-1.5">{t('tasks.raw_metrics')}</div>
                  <pre className="scroll-area max-h-48 rounded-xs border border-line bg-surface-2 p-2 font-mono text-[10.5px] leading-relaxed text-faint">
                    {JSON.stringify(data.metrics, null, 2)}
                  </pre>
                </div>
              </>
            ) : null}
          </Panel>

          <div className="space-y-4">
            <Panel title={t('tasks.evidence')} meta={`${data.evidence_files.length}`} tone={evidenceTone === 'fail' ? 'fail' : 'default'}>
              {data.evidence_files.length === 0 ? (
                <p className="text-[11.5px] leading-relaxed text-faint">{t('integrity.none_hint')}</p>
              ) : (
                <ul className="space-y-2">
                  {data.evidence_files.map((file) => (
                    <li key={file.evidence_id} className="flex items-start gap-2">
                      <span
                        className={cn(
                          'mt-1 h-[6px] w-[6px] shrink-0 rounded-full',
                          file.integrity === 'ok' ? 'bg-pass' : 'bg-fail',
                        )}
                      />
                      <div className="min-w-0">
                        <div className="truncate font-mono text-[10.5px] text-ink-2">{file.evidence_id}</div>
                        <div className="truncate font-mono text-[10px] text-faint">
                          {file.path} · {formatBytes(file.size_bytes, i18n.language)}
                        </div>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>

            <Panel title={t('tasks.events')} meta={`${data.events.length}`}>
              <div className="scroll-area max-h-[300px]">
                <Timeline task={data} />
              </div>
            </Panel>
          </div>
        </div>
      ) : null}

      {tab === 'checks' ? (
        <div className="panel overflow-hidden">
          <CheckList rows={data.rows} />
        </div>
      ) : null}

      {tab === 'evidence' ? (
        <div className="panel overflow-hidden">
          {data.evidence_files.length === 0 ? (
            <EmptyState title={t('evidence.empty')} hint={t('integrity.none_hint')} />
          ) : (
            <DataTable>
              <THead>
                <Th>{t('evidence.col_id')}</Th>
                <Th>{t('evidence.col_path')}</Th>
                <Th width={70}>{t('evidence.col_type')}</Th>
                <Th width={90} align="right">{t('evidence.col_size')}</Th>
                <Th width={110}>{t('evidence.col_integrity')}</Th>
                <Th width={160} className="hidden lg:table-cell">{t('evidence.hash')}</Th>
              </THead>
              <TBody>
                {data.evidence_files.map((file) => (
                  <Tr key={file.evidence_id}>
                    <Td mono className="whitespace-nowrap text-ink-2">{file.evidence_id}</Td>
                    <Td mono className="max-w-[280px] truncate text-faint">{file.path}</Td>
                    <Td mono muted>{file.type}</Td>
                    <Td mono align="right" muted>{formatBytes(file.size_bytes, i18n.language)}</Td>
                    <Td><IntegrityChip state={file.integrity === 'ok' ? 'ok' : 'broken'} /></Td>
                    <Td mono className="hidden lg:table-cell text-faint">
                      <span title={file.sha256}>{file.sha256.slice(0, 16)}…</span>
                    </Td>
                  </Tr>
                ))}
              </TBody>
            </DataTable>
          )}
        </div>
      ) : null}

      {tab === 'events' ? (
        <div className="panel overflow-hidden p-4">
          <Timeline task={data} />
        </div>
      ) : null}

      {tab === 'report' ? (
        <div className="panel overflow-hidden">
          <div className="flex items-center justify-between border-b border-line px-3.5 py-2">
            <span className="label">{t('reports.frame_title')}</span>
            <a
              href={api.reportUrl(data.task_id)}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 font-mono text-[10.5px] text-muted transition-colors duration-120 hover:text-accent"
            >
              {t('reports.open_new_tab')}
              <ExternalLink size={11} aria-hidden />
            </a>
          </div>
          <iframe
            title={t('reports.frame_title')}
            src={api.reportUrl(data.task_id)}
            className="h-[72vh] w-full border-0 bg-bg"
          />
        </div>
      ) : null}
    </div>
  )
}
