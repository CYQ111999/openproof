import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  Box,
  CheckCircle2,
  Copy,
  Cpu,
  GitBranch,
  Plus,
  Terminal,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Code, DataTable, Field, TBody, Td, Th, THead, Tr } from '@/components/ui/data'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/feedback'
import { PageHeader, Panel, Reading } from '@/components/ui/panel'
import { Button, Separator } from '@/components/ui/primitives'
import { DemoChip, ReservedChip } from '@/components/ui/status'
import { api } from '@/lib/api'
import { cn } from '@/lib/cn'
import { formatRelativeShort } from '@/lib/format'
import { useAsync, useLiveEvents, useNow } from '@/lib/hooks'
import type { Agent } from '@/lib/types'

function AgentRow({
  agent,
  active,
  onSelect,
}: {
  agent: Agent
  active: boolean
  onSelect: () => void
}) {
  const { t } = useTranslation()
  return (
    <button
      type="button"
      onClick={onSelect}
      className={cn(
        'flex w-full items-start gap-2.5 border-l-2 px-3 py-2.5 text-left transition-colors duration-120',
        active
          ? 'border-accent bg-surface-2'
          : 'border-transparent hover:border-line-hard hover:bg-surface-2/60',
      )}
    >
      <Box
        size={14}
        className={cn('mt-0.5 shrink-0', active ? 'text-accent' : 'text-faint')}
        aria-hidden
      />
      <span className="min-w-0 flex-1">
        <span className="flex items-baseline gap-2">
          <span className={cn('truncate text-[12.5px]', active ? 'text-ink' : 'text-ink-2')}>
            {agent.name}
          </span>
          <span
            className={cn(
              'ml-auto h-[5px] w-[5px] shrink-0 rounded-full',
              agent.healthy ? 'bg-pass' : 'bg-warn',
            )}
          />
        </span>
        <span className="mt-0.5 block truncate font-mono text-[10px] text-faint">{agent.id}</span>
        <span className="mt-1 flex items-center gap-2 font-mono text-[9.5px] text-faint">
          <span className={agent.origin === 'builtin' ? 'text-accent/70' : 'text-muted'}>
            {agent.origin === 'builtin' ? t('agents.builtin') : t('agents.external')}
          </span>
          <span>·</span>
          <span>{agent.tasks.total} {t('agents.runs')}</span>
        </span>
      </span>
    </button>
  )
}

function AgentDetail({ agent }: { agent: Agent }) {
  const { t, i18n } = useTranslation()
  const now = useNow()
  const [copied, setCopied] = useState(false)

  const copyId = () => {
    void navigator.clipboard?.writeText(agent.id).then(() => {
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1400)
    })
  }

  return (
    <div className="space-y-4">
      <Panel>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="mb-1 flex items-center gap-2">
              <span className="label">{t('agents.detail_title')}</span>
              <span
                className={cn(
                  'inline-flex items-center gap-1 rounded-xs border px-1.5 py-[1px] font-mono text-[9.5px] uppercase tracking-[0.06em]',
                  agent.healthy
                    ? 'border-[rgba(69,209,149,.30)] bg-[rgba(69,209,149,.09)] text-pass'
                    : 'border-[rgba(244,189,80,.30)] bg-[rgba(244,189,80,.09)] text-warn',
                )}
              >
                {agent.healthy ? <CheckCircle2 size={9} /> : <AlertTriangle size={9} />}
                {agent.healthy ? t('agents.available') : t('agents.degraded')}
              </span>
            </div>
            <h2 className="truncate text-[18px] text-ink">{agent.name}</h2>
            <button
              type="button"
              onClick={copyId}
              className="mt-1 inline-flex items-center gap-1.5 font-mono text-[11px] text-faint transition-colors duration-120 hover:text-ink-2"
              title={t('common.copy')}
            >
              {agent.id}
              <Copy size={10} aria-hidden />
              {copied ? <span className="text-pass">{t('common.copied')}</span> : null}
            </button>
          </div>
          <div className="flex flex-wrap gap-2">
            {agent.capabilities.map((capability) => (
              <span
                key={capability.name}
                className="rounded-xs border border-line bg-surface-2 px-2 py-1 font-mono text-[10px] text-ink-2"
              >
                {capability.name}
              </span>
            ))}
          </div>
        </div>

        <Separator className="my-4" />

        <div className="grid gap-x-6 gap-y-4 sm:grid-cols-2 lg:grid-cols-4">
          <Field label={t('agents.version')} mono>v{agent.version || '—'}</Field>
          <Field label={t('agents.origin')} mono>{agent.kind}</Field>
          <Field label={t('agents.trust')} mono>{agent.trust}</Field>
          <Field label={t('agents.license')} mono>
            {agent.license.spdx ?? '—'}
          </Field>
        </div>
      </Panel>

      <div className="grid gap-4 sm:grid-cols-3">
        <Reading label={t('agents.runs')} value={agent.tasks.total} className="panel" />
        <Reading label={t('exec.succeeded')} value={agent.tasks.succeeded} tone="text-pass" className="panel" />
        <div className="panel px-4 py-3.5">
          <div className="label mb-2">{t('agents.last_run')}</div>
          <div className="text-[12.5px] text-ink-2">
            {agent.tasks.last_run
              ? formatRelativeShort(agent.tasks.last_run, i18n.language, now)
              : t('agents.never_run')}
          </div>
          <div className="mt-1 truncate font-mono text-3xs text-faint">
            {t('agents.succeeded_failed', { ok: agent.tasks.succeeded, failed: agent.tasks.failed })}
          </div>
        </div>
      </div>

      {agent.problems.length > 0 ? (
        <Panel title={t('agents.problems')} tone="warn">
          <ul className="space-y-1.5">
            {agent.problems.map((problem, index) => (
              <li key={index} className="flex items-start gap-2 text-[11.5px] leading-relaxed text-warn">
                <AlertTriangle size={12} className="mt-0.5 shrink-0" aria-hidden />
                {problem}
              </li>
            ))}
          </ul>
        </Panel>
      ) : null}

      <Panel title={t('agents.capabilities')} flush>
        <DataTable>
          <THead>
            <Th>{t('agents.capabilities')}</Th>
            <Th width={110}>{t('agents.capability_transport')}</Th>
            <Th width={90} align="right">{t('agents.capability_timeout')}</Th>
            <Th className="hidden md:table-cell">{t('agents.capability_inputs')}</Th>
            <Th className="hidden md:table-cell">{t('agents.capability_outputs')}</Th>
            <Th width={130} className="hidden lg:table-cell">{t('agents.network_hosts')}</Th>
          </THead>
          <TBody>
            {agent.capabilities.map((capability) => (
              <Tr key={capability.name}>
                <Td mono className="text-ink-2">{capability.name}</Td>
                <Td mono muted>{capability.transport}</Td>
                <Td mono align="right" muted>{capability.timeout_s}s</Td>
                <Td mono muted className="hidden md:table-cell">
                  {capability.inputs.length ? capability.inputs.join(', ') : '—'}
                </Td>
                <Td mono muted className="hidden md:table-cell">
                  {capability.outputs.length ? capability.outputs.join(', ') : '—'}
                </Td>
                <Td mono muted className="hidden lg:table-cell">
                  {capability.network_hosts.length === 0 ? (
                    <span className="text-faint">{t('agents.no_network')}</span>
                  ) : (
                    capability.network_hosts.join(', ')
                  )}
                </Td>
              </Tr>
            ))}
          </TBody>
        </DataTable>
      </Panel>

      <Panel
        title={t('agents.collab_map')}
        meta={<DemoChip />}
      >
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 rounded-sm border border-line bg-surface-2 px-2.5 py-1.5">
            <Cpu size={12} className="text-accent" aria-hidden />
            <span className="font-mono text-[11px] text-ink-2">{agent.id}</span>
          </div>
          <svg width="40" height="8" viewBox="0 0 40 8" aria-hidden>
            <line x1="0" y1="4" x2="40" y2="4" stroke="rgba(150,172,200,.3)" strokeWidth="1" strokeDasharray="3 3" />
          </svg>
          <div className="flex items-center gap-2 rounded-sm border border-dashed border-line-hard px-2.5 py-1.5">
            <GitBranch size={12} className="text-faint" aria-hidden />
            <span className="font-mono text-[11px] text-faint">peer agent</span>
          </div>
          <p className="w-full text-[11px] leading-relaxed text-faint">{t('agents.collab_demo_note')}</p>
        </div>
      </Panel>
    </div>
  )
}

export function AgentsPage() {
  const { t } = useTranslation()
  const agents = useAsync(() => api.agents(), [])
  useLiveEvents(() => agents.refresh(), {}, [agents.refresh])
  const [selected, setSelected] = useState<string | null>(null)

  if (agents.loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-14 w-full" />
        <div className="grid gap-4 lg:grid-cols-[340px_1fr]">
          <Skeleton className="h-72" />
          <Skeleton className="h-72" />
        </div>
      </div>
    )
  }

  if (agents.error) return <ErrorState error={agents.error} onRetry={agents.refresh} />

  const data = agents.data!
  const current = data.agents.find((agent) => agent.id === selected) ?? data.agents[0] ?? null

  return (
    <div className="space-y-5">
      <PageHeader
        kicker={t('agents.kicker')}
        title={t('agents.title')}
        subtitle={t('agents.subtitle')}
        actions={
          <>
            <Button
              size="sm"
              icon={<Plus size={12} />}
              disabled
              title={t('agents.add_hint')}
            >
              {t('agents.add_agent')}
            </Button>
            <ReservedChip />
          </>
        }
      />

      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Reading label={t('nav.agents')} value={data.totals.total} className="panel" />
        <Reading label={t('agents.builtin')} value={data.totals.builtin} className="panel" />
        <Reading label={t('agents.external_short')} value={data.totals.external} className="panel" />
        <Reading
          label={t('agents.degraded')}
          value={data.totals.degraded}
          tone={data.totals.degraded > 0 ? 'text-warn' : undefined}
          className="panel"
        />
      </div>

      {data.agents.length === 0 ? (
        <EmptyState
          title={t('agents.no_agents')}
          hint={t('agents.add_hint')}
          icon={<Terminal size={20} strokeWidth={1.3} />}
          action={<Code>openproof module list</Code>}
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,320px)_minmax(0,1fr)]">
          <div className="panel overflow-hidden self-start">
            <div className="panel-head">
              <h2 className="label">{t('agents.select_agent')}</h2>
              <span className="font-mono text-3xs text-faint">{data.agents.length}</span>
            </div>
            <ul className="divide-y divide-line-soft">
              {data.agents.map((agent) => (
                <li key={agent.id}>
                  <AgentRow
                    agent={agent}
                    active={current?.id === agent.id}
                    onSelect={() => setSelected(agent.id)}
                  />
                </li>
              ))}
            </ul>
          </div>

          <div className="min-w-0">
            {current ? <AgentDetail agent={current} /> : <EmptyState title={t('agents.detail_empty')} />}
          </div>
        </div>
      )}

      <div className="flex items-center justify-between border-t border-line pt-3">
        <span className="font-mono text-[10px] text-faint">
          {t('agents.count', { count: data.totals.total })} · {t('app.tagline')}
        </span>
        <Link to="/constellation" className="font-mono text-[10px] text-muted hover:text-accent">
          {t('nav.constellation')} →
        </Link>
      </div>
    </div>
  )
}
