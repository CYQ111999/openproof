import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ChevronDown,
  ChevronRight,
  Copy,
  Download,
  FileCode2,
  FileJson,
  FileText,
  FolderTree,
  ShieldAlert,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Code } from '@/components/ui/data'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/feedback'
import { PageHeader } from '@/components/ui/panel'
import { Button } from '@/components/ui/primitives'
import { api } from '@/lib/api'
import { cn } from '@/lib/cn'
import { formatBytes } from '@/lib/format'
import { useAsync } from '@/lib/hooks'
import type { EvidenceFile } from '@/lib/types'

type Item = EvidenceFile & { task_id: string; module_id: string; task_state: string }

function iconFor(type: string, path: string) {
  if (type === 'json' || path.endsWith('.json')) return FileJson
  if (/\.(py|js|ts|tsx|go|rs|java|sh)$/.test(path)) return FileCode2
  return FileText
}

export function ArtifactsPage() {
  const { t, i18n } = useTranslation()
  const evidence = useAsync(() => api.evidence(), [])
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({})
  const [selected, setSelected] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)

  const grouped = useMemo(() => {
    const items = (evidence.data?.items ?? []) as Item[]
    const map = new Map<string, Item[]>()
    for (const item of items) {
      const list = map.get(item.task_id) ?? []
      list.push(item)
      map.set(item.task_id, list)
    }
    return Array.from(map.entries())
  }, [evidence.data])

  const activeId = selected ?? grouped[0]?.[1][0]?.evidence_id ?? null
  const preview = useAsync(
    () => (activeId ? api.evidencePreview(activeId) : Promise.reject(new Error('no selection'))),
    [activeId],
    { enabled: Boolean(activeId) },
  )

  if (evidence.error) return <ErrorState error={evidence.error} onRetry={evidence.refresh} />

  const copy = () => {
    if (!preview.data) return
    void navigator.clipboard?.writeText(preview.data.content).then(() => {
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1400)
    })
  }

  return (
    <div className="space-y-5">
      <PageHeader
        kicker={t('artifacts.kicker')}
        title={t('artifacts.title')}
        subtitle={t('artifacts.subtitle')}
        actions={
          <>
            <span className="rounded-xs border border-line bg-surface-2 px-1.5 py-1 font-mono text-[9.5px] uppercase tracking-[0.06em] text-faint">
              {t('artifacts.from_evidence')}
            </span>
            <Button size="sm" icon={<Download size={12} />} disabled title={t('artifacts.download_disabled')}>
              {t('artifacts.download')}
            </Button>
          </>
        }
      />

      {evidence.loading ? (
        <div className="grid gap-4 lg:grid-cols-[280px_1fr]">
          <Skeleton className="h-72" />
          <Skeleton className="h-72" />
        </div>
      ) : grouped.length === 0 ? (
        <EmptyState
          title={t('artifacts.no_artifacts')}
          hint={t('artifacts.no_artifacts_hint')}
          icon={<FolderTree size={20} strokeWidth={1.3} />}
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,300px)_minmax(0,1fr)]">
          {/* tree */}
          <div className="panel self-start overflow-hidden">
            <div className="panel-head">
              <h2 className="label">{t('artifacts.tree')}</h2>
              <span className="font-mono text-3xs text-faint">{grouped.length}</span>
            </div>
            <ul className="scroll-area max-h-[64vh]">
              {grouped.map(([taskId, items]) => {
                const isCollapsed = collapsed[taskId]
                return (
                  <li key={taskId} className="border-b border-line-soft last:border-0">
                    <button
                      type="button"
                      onClick={() => setCollapsed((state) => ({ ...state, [taskId]: !state[taskId] }))}
                      className="flex w-full items-center gap-1.5 px-2.5 py-2 text-left transition-colors duration-120 hover:bg-surface-2"
                    >
                      {isCollapsed ? (
                        <ChevronRight size={11} className="shrink-0 text-faint" />
                      ) : (
                        <ChevronDown size={11} className="shrink-0 text-faint" />
                      )}
                      <span className="truncate font-mono text-[10.5px] text-ink-2">{taskId}</span>
                      <span className="ml-auto shrink-0 font-mono text-[9px] text-faint">{items.length}</span>
                    </button>
                    {!isCollapsed ? (
                      <ul className="pb-1">
                        {items.map((item) => {
                          const Icon = iconFor(item.type, item.path)
                          const active = item.evidence_id === activeId
                          return (
                            <li key={item.evidence_id}>
                              <button
                                type="button"
                                onClick={() => setSelected(item.evidence_id)}
                                className={cn(
                                  'flex w-full items-center gap-2 border-l-2 py-1.5 pl-5 pr-2.5 text-left transition-colors duration-120',
                                  active
                                    ? 'border-accent bg-surface-2'
                                    : 'border-transparent hover:bg-surface-2/60',
                                )}
                              >
                                <Icon
                                  size={11}
                                  className={cn('shrink-0', active ? 'text-accent' : 'text-faint')}
                                  aria-hidden
                                />
                                <span className="min-w-0 flex-1">
                                  <span className="block truncate font-mono text-[10.5px] text-ink-2">
                                    {item.path.split('/').pop()}
                                  </span>
                                  <span className="block truncate font-mono text-[9px] text-faint">
                                    {item.path}
                                  </span>
                                </span>
                                {item.integrity === 'broken' ? (
                                  <ShieldAlert size={10} className="shrink-0 text-fail" aria-hidden />
                                ) : null}
                              </button>
                            </li>
                          )
                        })}
                      </ul>
                    ) : null}
                  </li>
                )
              })}
            </ul>
          </div>

          {/* preview */}
          <div className="panel min-w-0 overflow-hidden">
            {preview.loading ? (
              <div className="space-y-2 p-4">
                <Skeleton className="h-3 w-1/3" />
                <Skeleton className="h-40 w-full" />
              </div>
            ) : preview.error ? (
              <EmptyState compact title={t('artifacts.select_file')} hint={t('artifacts.select_file_hint')} />
            ) : preview.data ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-3.5 py-2">
                  <div className="min-w-0">
                    <div className="truncate font-mono text-[11px] text-ink-2">{preview.data.path}</div>
                    <div className="mt-0.5 flex flex-wrap items-center gap-x-2.5 font-mono text-[9.5px] text-faint">
                      <span>{preview.data.evidence_id}</span>
                      <span>·</span>
                      <span>{formatBytes(preview.data.bytes, i18n.language)}</span>
                      <span>·</span>
                      <span>{preview.data.type}</span>
                      <span>·</span>
                      <span>{preview.data.task_id}</span>
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Button size="sm" variant="ghost" icon={<Copy size={11} />} onClick={copy}>
                      {copied ? t('common.copied') : t('common.copy')}
                    </Button>
                    <Link to={`/tasks/${preview.data.task_id}`}>
                      <Button size="sm" variant="ghost">{t('tasks.open_detail')}</Button>
                    </Link>
                  </div>
                </div>

                {preview.data.truncated ? (
                  <div className="border-b border-[rgba(244,189,80,.24)] bg-[rgba(244,189,80,.06)] px-3.5 py-1.5 text-[10.5px] text-warn">
                    {t('artifacts.truncated')}
                  </div>
                ) : null}

                <pre className="scroll-area h-[max(320px,58vh)] bg-surface-2/30 p-3 font-mono text-[10.5px] leading-[1.7] text-ink-2">
                  {preview.data.content}
                </pre>

                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-line px-3.5 py-2 font-mono text-[9.5px] text-faint">
                  <span>{t('artifacts.version')} · {t('artifacts.version_single')}</span>
                  <Code className="!py-0 !text-[9.5px]">{preview.data.evidence_id}</Code>
                  <span className="ml-auto">{t('artifacts.from_evidence')}</span>
                </div>
              </>
            ) : (
              <EmptyState title={t('artifacts.select_file')} hint={t('artifacts.select_file_hint')} />
            )}
          </div>
        </div>
      )}
    </div>
  )
}
