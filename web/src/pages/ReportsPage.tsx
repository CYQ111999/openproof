import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ExternalLink, FileText, RefreshCw } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { EmptyState, ErrorState, Skeleton } from '@/components/ui/feedback'
import { PageHeader } from '@/components/ui/panel'
import { Button } from '@/components/ui/primitives'
import { ExecChip, VerdictChip } from '@/components/ui/status'
import { api } from '@/lib/api'
import { cn } from '@/lib/cn'
import { formatDateTime, formatRelativeShort } from '@/lib/format'
import { useAsync, useNow } from '@/lib/hooks'

export function ReportsPage() {
  const { taskId } = useParams<{ taskId: string }>()
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const now = useNow()
  const [verify, setVerify] = useState(true)
  const [reloadKey, setReloadKey] = useState(0)
  const tasks = useAsync(() => api.tasks({ limit: 200 }), [])

  const items = useMemo(() => tasks.data?.items ?? [], [tasks.data])
  const current = useMemo(() => {
    if (taskId) return items.find((task) => task.task_id === taskId) ?? null
    return items[0] ?? null
  }, [items, taskId])

  if (tasks.error) return <ErrorState error={tasks.error} onRetry={tasks.refresh} />

  return (
    <div className="space-y-5">
      <PageHeader
        kicker={t('reports.kicker')}
        title={t('reports.title')}
        subtitle={t('reports.subtitle')}
        actions={
          current ? (
            <>
              <label className="flex cursor-pointer items-center gap-1.5 font-mono text-[10.5px] text-muted">
                <input
                  type="checkbox"
                  checked={verify}
                  onChange={(event) => setVerify(event.target.checked)}
                  className="h-3 w-3 accent-[#4ee0c8]"
                />
                {t('reports.verify')}
              </label>
              <Button
                size="sm"
                icon={<RefreshCw size={12} />}
                onClick={() => setReloadKey((key) => key + 1)}
              >
                {t('common.refresh')}
              </Button>
              <a href={api.reportUrl(current.task_id, verify)} target="_blank" rel="noreferrer">
                <Button size="sm" variant="primary" icon={<ExternalLink size={12} />}>
                  {t('reports.open_new_tab')}
                </Button>
              </a>
            </>
          ) : null
        }
      />

      {tasks.loading ? (
        <div className="grid gap-4 lg:grid-cols-[280px_1fr]">
          <Skeleton className="h-64" />
          <Skeleton className="h-64" />
        </div>
      ) : items.length === 0 ? (
        <EmptyState title={t('reports.no_report')} icon={<FileText size={20} strokeWidth={1.3} />} />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,272px)_minmax(0,1fr)]">
          <div className="panel self-start overflow-hidden">
            <div className="panel-head">
              <h2 className="label">{t('reports.list')}</h2>
              <span className="font-mono text-3xs text-faint">{items.length}</span>
            </div>
            <ul className="scroll-area max-h-[70vh] divide-y divide-line-soft">
              {items.map((task) => (
                <li key={task.task_id}>
                  <button
                    type="button"
                    onClick={() => navigate(`/reports/${task.task_id}`)}
                    className={cn(
                      'flex w-full flex-col gap-1 border-l-2 px-3 py-2 text-left transition-colors duration-120',
                      current?.task_id === task.task_id
                        ? 'border-accent bg-surface-2'
                        : 'border-transparent hover:bg-surface-2/60',
                    )}
                  >
                    <span className="flex items-center gap-1.5">
                      <span className="truncate font-mono text-[11px] text-ink-2">{task.task_id}</span>
                      {task.has_report ? (
                        <FileText size={10} className="shrink-0 text-faint" aria-hidden />
                      ) : null}
                    </span>
                    <span className="flex items-center gap-1.5">
                      <VerdictChip verdict={task.verdict} />
                      <ExecChip state={task.state} />
                    </span>
                    <span className="font-mono text-[9.5px] text-faint">
                      {formatRelativeShort(task.created_at, i18n.language, now)}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>

          <div className="panel min-w-0 overflow-hidden">
            {current ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-3.5 py-2">
                  <div className="min-w-0">
                    <div className="truncate font-mono text-[11.5px] text-ink-2">{current.task_id}</div>
                    <div className="font-mono text-[9.5px] text-faint">
                      {formatDateTime(current.created_at, i18n.language)} · {current.module_id}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <VerdictChip verdict={current.verdict} />
                    <Link
                      to={`/tasks/${current.task_id}`}
                      className="font-mono text-[10.5px] text-muted transition-colors duration-120 hover:text-accent"
                    >
                      {t('tasks.open_detail')} →
                    </Link>
                  </div>
                </div>
                <iframe
                  key={`${current.task_id}:${verify}:${reloadKey}`}
                  title={t('reports.frame_title')}
                  src={api.reportUrl(current.task_id, verify)}
                  className="h-[78vh] w-full border-0 bg-bg"
                />
              </>
            ) : (
              <EmptyState title={t('reports.select')} hint={t('reports.select_hint')} />
            )}
          </div>
        </div>
      )}

      <div className="border-t border-line pt-3 font-mono text-[10px] text-faint">
        {t('reports.verify_hint')}
      </div>
    </div>
  )
}
