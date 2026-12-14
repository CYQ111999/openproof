import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowUpRight,
  FileText,
  Radar,
  RefreshCw,
  ShieldAlert,
  Terminal,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Legend, Ring, Spectrum } from '@/components/ui/charts'
import { Code, DataTable, Field, TBody, Td, Th, THead, Tr } from '@/components/ui/data'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/feedback'
import { PageHeader, Panel, Reading, SectionTitle } from '@/components/ui/panel'
import { Button } from '@/components/ui/primitives'
import { ExecChip, IntegrityChip, VerdictChip } from '@/components/ui/status'
import { api } from '@/lib/api'
import { cn } from '@/lib/cn'
import { formatDateTime, formatDuration, formatRelativeShort } from '@/lib/format'
import { useAsync, useLiveEvents, useNow } from '@/lib/hooks'
import type { Health, Overview, TaskSummary } from '@/lib/types'

function SignalColumn({
  label,
  value,
  unit,
  tone,
  children,
  divider,
}: {
  label: string
  value: string | number
  unit?: string
  tone?: string
  children?: React.ReactNode
  divider?: boolean
}) {
  return (
    <div className={cn('min-w-0 p-4', divider && 'border-line md:border-l')}>
      <div className="label mb-2.5">{label}</div>
      <div className="mb-3 flex items-baseline gap-1.5">
        <span className={cn('reading text-[26px] leading-none', tone)}>{value}</span>
        {unit ? <span className="font-mono text-[11px] text-faint">{unit}</span> : null}
      </div>
      {children}
    </div>
  )
}

function TaskRow({ task }: { task: TaskSummary }) {
  const { i18n } = useTranslation()
  const now = useNow()
  return (
    <Tr>
      <Td>
        <Link to={`/tasks/${task.task_id}`} className="group flex min-w-0 flex-col gap-0.5">
          <span className="font-mono text-[11.5px] text-ink-2 transition-colors duration-120 group-hover:text-accent">
            {task.task_id}
          </span>
          <span className="truncate font-mono text-[10px] text-faint">{task.module_id}</span>
        </Link>
      </Td>
      <Td className="hidden sm:table-cell">
        <span className="truncate text-[11.5px] text-muted">{task.subject_label}</span>
      </Td>
      <Td>
        <ExecChip state={task.state} />
      </Td>
      <Td>
        <VerdictChip verdict={task.verdict} />
      </Td>
      <Td className="hidden md:table-cell">
        <IntegrityChip state={task.evidence.state} />
      </Td>
      <Td align="right" mono className="hidden lg:table-cell text-faint">
        {formatDuration(task.duration_ms)}
      </Td>
      <Td align="right" mono className="hidden text-faint sm:table-cell">
        <span title={formatDateTime(task.created_at, i18n.language)}>
          {formatRelativeShort(task.created_at, i18n.language, now)}
        </span>
      </Td>
    </Tr>
  )
}

export function DashboardPage() {
  const { t, i18n } = useTranslation()
  const now = useNow()
  const overview = useAsync<Overview>(() => api.overview(), [])
  const health = useAsync<Health>(() => api.health(), [])
  useLiveEvents(() => {
    overview.refresh()
    health.refresh()
  }, {}, [overview.refresh, health.refresh])

  if (overview.loading) {
    return (
      <div className="space-y-5">
        <Skeleton className="h-16 w-full" />
        <Skeleton className="h-40 w-full" />
        <div className="grid gap-4 lg:grid-cols-3">
          <Skeleton className="h-64 lg:col-span-2" />
          <Skeleton className="h-64" />
        </div>
      </div>
    )
  }

  if (overview.error) {
    return <ErrorState error={overview.error} onRetry={overview.refresh} />
  }

  const data = overview.data!
  const { tasks, evidence, agents } = data
  const latest = data.recent_tasks[0]
  const brokenTasks = data.recent_tasks.filter((task) => task.evidence.state === 'broken')
  const running = tasks.states.running
  const verdictTotal = Object.values(tasks.verdicts).reduce((sum, value) => sum + value, 0)

  return (
    <div className="space-y-6">
      <PageHeader
        kicker={t('dashboard.kicker')}
        title={t('dashboard.title')}
        subtitle={t('dashboard.subtitle')}
        actions={
          <>
            <Button size="sm" icon={<RefreshCw size={12} />} onClick={overview.refresh} loading={overview.refreshing}>
              {t('common.refresh')}
            </Button>
            {latest ? (
              <Link to={`/reports/${latest.task_id}`}>
                <Button size="sm" variant="primary" icon={<FileText size={12} />}>
                  {t('dashboard.quick_open_report')}
                </Button>
              </Link>
            ) : null}
          </>
        }
      />

      {/* Integrity warning sits above everything: an untrustworthy result must
          be read before any number is trusted. */}
      {evidence.broken > 0 ? (
        <div className="flex flex-wrap items-center gap-3 rounded-sm border border-[rgba(255,107,116,.32)] bg-[rgba(255,107,116,.07)] px-3.5 py-2.5">
          <ShieldAlert size={15} className="shrink-0 text-fail" aria-hidden />
          <p className="min-w-0 flex-1 text-[12.5px] leading-relaxed text-ink-2">
            {t('dashboard.untrusted_banner', { count: evidence.broken })}
          </p>
          <Link
            to="/evidence"
            className="shrink-0 font-mono text-[11px] text-fail underline decoration-[rgba(255,107,116,.4)] underline-offset-2 hover:decoration-fail"
          >
            {t('dashboard.untrusted_action')}
          </Link>
        </div>
      ) : null}

      {/* ---------------------------------------------------------------
          Three signals. One panel, three columns, three glyph shapes.
      --------------------------------------------------------------- */}
      <section className="panel overflow-hidden">
        <div className="flex items-center justify-between border-b border-line px-4 py-2">
          <span className="label">{t('signals.three_signals')}</span>
          <span className="font-mono text-3xs text-faint">
            {formatDateTime(data.generated_at, i18n.language)}
          </span>
        </div>
        <div className="grid md:grid-cols-3">
          <SignalColumn
            label={t('signals.execution')}
            value={tasks.total}
            unit={t('dashboard.records')}
          >
            <Spectrum
              segments={[
                { tone: 'pass', value: tasks.states.succeeded, label: t('exec.succeeded') },
                { tone: 'fail', value: tasks.states.failed, label: t('exec.failed') },
                { tone: 'accent', value: tasks.states.running, label: t('exec.running') },
                { tone: 'skip', value: tasks.states.queued + tasks.states.cancelled, label: t('exec.queued') },
              ]}
            />
            <div className="mt-2.5 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[10px] text-faint">
              <span className="text-pass">{tasks.states.succeeded} {t('exec.succeeded')}</span>
              <span className="text-fail">{tasks.states.failed} {t('exec.failed')}</span>
              {running > 0 ? (
                <span className="text-accent">{running} {t('exec.running')}</span>
              ) : null}
            </div>
          </SignalColumn>

          <SignalColumn
            label={t('signals.verdict')}
            value={tasks.verdicts.FAIL + tasks.verdicts.WARNING}
            unit={t('verification.failing')}
            divider
          >
            <Spectrum
              segments={[
                { tone: 'fail', value: tasks.verdicts.FAIL, label: t('status.FAIL') },
                { tone: 'warn', value: tasks.verdicts.WARNING, label: t('status.WARNING') },
                { tone: 'error', value: tasks.verdicts.ERROR, label: t('status.ERROR') },
                { tone: 'skip', value: tasks.verdicts.SKIPPED, label: t('status.SKIPPED') },
                { tone: 'pass', value: tasks.verdicts.PASS, label: t('status.PASS') },
              ]}
            />
            <div className="mt-2.5">
              <Legend
                items={[
                  { tone: 'pass', label: t('status.PASS'), value: tasks.verdicts.PASS },
                  { tone: 'fail', label: t('status.FAIL'), value: tasks.verdicts.FAIL },
                  { tone: 'warn', label: t('status.WARNING'), value: tasks.verdicts.WARNING },
                  { tone: 'skip', label: t('status.SKIPPED'), value: tasks.verdicts.SKIPPED },
                ]}
              />
              {tasks.no_verdict > 0 ? (
                <div className="mt-1.5 font-mono text-[10px] text-faint">
                  {tasks.no_verdict} × {t('status.no_verdict')}
                </div>
              ) : null}
            </div>
          </SignalColumn>

          <SignalColumn
            label={t('signals.integrity')}
            value={evidence.tasks.ok}
            unit={`/ ${evidence.tasks.ok + evidence.tasks.broken}`}
            divider
            tone={evidence.tasks.broken > 0 ? 'text-fail' : undefined}
          >
            <div className="flex items-center gap-3">
              <Ring
                value={evidence.tasks.ok}
                max={Math.max(1, evidence.tasks.ok + evidence.tasks.broken)}
                size={44}
                stroke={3.5}
                tone={evidence.tasks.broken > 0 ? 'fail' : evidence.tasks.ok > 0 ? 'pass' : 'skip'}
              />
              <div className="min-w-0 space-y-1 font-mono text-[10px] text-faint">
                <div className="flex items-center gap-1.5">
                  <span className="h-[5px] w-[5px] rounded-full bg-pass" />
                  {t('integrity.ok')} · {evidence.tasks.ok}
                </div>
                <div className={cn('flex items-center gap-1.5', evidence.tasks.broken > 0 && 'text-fail')}>
                  <span className="h-[5px] w-[5px] rounded-full bg-fail" />
                  {t('integrity.broken')} · {evidence.tasks.broken}
                </div>
                <div className="flex items-center gap-1.5">
                  <span className="h-[5px] w-[5px] rounded-full bg-skip" />
                  {t('integrity.none')} · {evidence.tasks.none}
                </div>
              </div>
            </div>
          </SignalColumn>
        </div>
      </section>

      {/* ---------------------------------------------------------------
          Running / agents strip
      --------------------------------------------------------------- */}
      <div className="grid gap-4 lg:grid-cols-3">
        <Panel
          title={t('dashboard.running_now')}
          meta={running > 0 ? `${running}` : '0'}
          className="lg:col-span-1"
          flush
        >
          {running > 0 ? (
            <div className="flex items-center gap-2 px-4 py-5 text-[12px] text-accent">
              <span className="h-1.5 w-1.5 rounded-full bg-accent" />
              {running} {t('exec.running')}
            </div>
          ) : (
            <EmptyState
              compact
              icon={<Radar size={18} strokeWidth={1.3} />}
              title={t('dashboard.no_running')}
              hint={t('dashboard.no_running_hint')}
            />
          )}
        </Panel>

        <Panel
          title={t('dashboard.agents')}
          meta={`${agents.total}`}
          className="lg:col-span-1"
          flush
        >
          <div className="grid grid-cols-3 divide-x divide-line">
            <Reading label={t('agents.builtin')} value={agents.builtin} />
            <Reading label={t('agents.external_short')} value={agents.external} />
            <Reading
              label={t('agents.degraded')}
              value={agents.degraded}
              tone={agents.degraded > 0 ? 'text-warn' : undefined}
            />
          </div>
          <div className="border-t border-line px-4 py-2">
            <Link
              to="/agents"
              className="inline-flex items-center gap-1 font-mono text-[11px] text-muted transition-colors duration-120 hover:text-accent"
            >
              {t('nav.agents')}
              <ArrowUpRight size={11} aria-hidden />
            </Link>
          </div>
        </Panel>

        <Panel title={t('dashboard.system')} meta={health.data?.version ?? '—'} className="lg:col-span-1">
          <div className="space-y-3">
            <Field label={t('dashboard.system_python')} mono>
              {health.data?.python ?? '—'}
            </Field>
            <Field label={t('dashboard.system_home')} mono>
              <Code className="max-w-full">{health.data?.home ?? '—'}</Code>
            </Field>
            <Field label={t('dashboard.system_uptime')} mono>
              {health.data ? formatRelativeShort(health.data.started_at, i18n.language, now) : '—'}
            </Field>
          </div>
        </Panel>
      </div>

      {/* ---------------------------------------------------------------
          Recent tasks + activity
      --------------------------------------------------------------- */}
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div>
          <SectionTitle
            index="01"
            title={t('dashboard.recent_tasks')}
            meta={t('common.showing', { shown: data.recent_tasks.length, total: tasks.total })}
            actions={
              <Link
                to="/tasks"
                className="font-mono text-[10.5px] uppercase tracking-[0.08em] text-muted transition-colors duration-120 hover:text-accent"
              >
                {t('nav.tasks')} →
              </Link>
            }
          />
          <div className="panel overflow-hidden">
            {data.recent_tasks.length === 0 ? (
              <EmptyState
                title={t('tasks.empty')}
                hint={t('dashboard.created_hint')}
                icon={<Terminal size={20} strokeWidth={1.3} />}
                action={
                  <Code className="!text-[11px]">openproof run --module verify.builtin --subject .</Code>
                }
              />
            ) : (
              <DataTable>
                <THead>
                  <Th>{t('tasks.col_task')}</Th>
                  <Th className="hidden sm:table-cell">{t('tasks.col_subject')}</Th>
                  <Th width={96}>{t('tasks.col_state')}</Th>
                  <Th width={92}>{t('tasks.col_verdict')}</Th>
                  <Th width={110} className="hidden md:table-cell">{t('tasks.col_evidence')}</Th>
                  <Th width={72} align="right" className="hidden lg:table-cell">{t('tasks.col_duration')}</Th>
                  <Th width={96} align="right" className="hidden sm:table-cell">{t('tasks.col_created')}</Th>
                </THead>
                <TBody>
                  {data.recent_tasks.map((task) => (
                    <TaskRow key={task.task_id} task={task} />
                  ))}
                </TBody>
              </DataTable>
            )}
          </div>
        </div>

        <div>
          <SectionTitle index="02" title={t('dashboard.recent_activity')} />
          <div className="panel overflow-hidden">
            {data.activity.length === 0 ? (
              <EmptyState compact title={t('dashboard.activity_empty')} />
            ) : (
              <ol className="scroll-area max-h-[420px] divide-y divide-line-soft">
                {data.activity.slice(0, 12).map((event) => (
                  <li key={`${event.task_id}-${event.seq}`} className="group flex gap-2.5 px-3 py-2">
                    <span
                      className={cn(
                        'mt-1.5 h-[5px] w-[5px] shrink-0 rounded-full',
                        event.level === 'error' ? 'bg-fail'
                          : event.level === 'warning' ? 'bg-warn'
                          : 'bg-line-hard',
                      )}
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-baseline gap-2">
                        <span className="truncate font-mono text-[10px] uppercase tracking-[0.06em] text-muted">
                          {event.type}
                        </span>
                        <span className="ml-auto shrink-0 font-mono text-[9.5px] text-faint">
                          {formatRelativeShort(event.at, i18n.language, now)}
                        </span>
                      </div>
                      {event.summary ? (
                        <p className="mt-0.5 line-clamp-2 text-[11px] leading-relaxed text-faint">
                          {event.summary}
                        </p>
                      ) : null}
                      <Link
                        to={`/tasks/${event.task_id}`}
                        className="mt-0.5 inline-block font-mono text-[9.5px] text-faint/80 transition-colors duration-120 hover:text-accent"
                      >
                        {event.task_id}
                      </Link>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </div>
        </div>
      </div>

      {/* ---------------------------------------------------------------
          Pending items: real counts, no invented urgency
      --------------------------------------------------------------- */}
      {brokenTasks.length > 0 ? (
        <div className="flex items-start gap-2.5 rounded-sm border border-line bg-surface-2 px-3.5 py-2.5">
          <AlertTriangle size={13} className="mt-0.5 shrink-0 text-warn" aria-hidden />
          <div className="text-[11.5px] leading-relaxed text-muted">
            {brokenTasks.map((task) => (
              <Link
                key={task.task_id}
                to={`/tasks/${task.task_id}`}
                className="mr-3 font-mono text-[11px] text-warn underline decoration-[rgba(244,189,80,.35)] underline-offset-2 hover:decoration-warn"
              >
                {task.task_id}
              </Link>
            ))}
            <span className="ml-1">{t('integrity.broken_hint')}</span>
          </div>
        </div>
      ) : null}

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { to: '/tasks', label: t('nav.tasks'), hint: t('tasks.subtitle'), icon: Terminal },
          { to: '/evidence', label: t('nav.evidence'), hint: t('evidence.subtitle'), icon: ShieldAlert },
          { to: '/constellation', label: t('nav.constellation'), hint: t('constellation.subtitle'), icon: Radar },
          { to: '/reports', label: t('nav.reports'), hint: t('reports.subtitle'), icon: FileText },
        ].map((item) => (
          <Link
            key={item.to}
            to={item.to}
            className="group flex min-h-[64px] items-start gap-3 rounded-sm border border-line bg-surface px-3.5 py-3 transition-colors duration-120 hover:border-line-hard hover:bg-surface-2"
          >
            <item.icon size={14} className="mt-0.5 shrink-0 text-faint group-hover:text-accent" aria-hidden />
            <span className="min-w-0">
              <span className="block text-[12.5px] text-ink-2 group-hover:text-ink">{item.label}</span>
              <span className="mt-0.5 line-clamp-2 block text-[10.5px] leading-snug text-faint">{item.hint}</span>
            </span>
            <ArrowUpRight
              size={12}
              className="ml-auto shrink-0 text-faint/50 transition-colors duration-120 group-hover:text-accent"
              aria-hidden
            />
          </Link>
        ))}
      </div>

      <div className="flex items-center justify-between border-t border-line pt-3">
        <span className="font-mono text-[10px] text-faint">
          {verdictTotal} {t('verification.total_checks')} · {evidence.files} {t('dashboard.evidence_files')}
        </span>
        <span className="font-mono text-[10px] text-faint/70">{t('dashboard.created_hint')}</span>
      </div>
    </div>
  )
}
