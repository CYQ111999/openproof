import { useMemo, useState } from 'react'
import { GitBranch, Sparkles } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { EmptyState, ErrorState } from '@/components/ui/feedback'
import { Field, FieldGrid } from '@/components/ui/data'
import { PageHeader, Panel } from '@/components/ui/panel'
import { Button, Input } from '@/components/ui/primitives'
import { ApiError, api } from '@/lib/api'
import { useAsync, useLiveEvents } from '@/lib/hooks'
import { TONE_CLASS, type Tone } from '@/lib/tone'
import type { GovernanceNode, GovernanceTimeline, TimelineState } from '@/lib/types'

const STATE_TONE: Record<TimelineState, Tone> = {
  normal: 'pass',
  suggested_branch: 'warn',
  unauthorized_deviation: 'fail',
  historical_rollback: 'error',
}

/** A commit-like timeline drawn with plain CSS; no graph library is involved. */
function BranchGraph({ nodes, selected, onSelect }: {
  nodes: GovernanceNode[]
  selected: string
  onSelect: (id: string) => void
}) {
  const { t } = useTranslation()
  return (
    <div className="relative pl-5">
      <div className="absolute bottom-4 left-[7px] top-4 w-px bg-line" aria-hidden />
      <div className="space-y-2">
        {nodes.map((node) => {
          const palette = TONE_CLASS[STATE_TONE[node.state] ?? 'neutral']
          const active = node.node_id === selected
          return (
            <button
              key={node.node_id}
              type="button"
              data-testid={`gov-node-${node.version}`}
              onClick={() => onSelect(node.node_id)}
              className={`relative flex w-full items-start gap-3 rounded-sm border px-3 py-2.5 text-left transition-colors ${active ? palette.border : 'border-line'} ${active ? palette.bg : 'bg-surface-2'} hover:border-line-hard`}
            >
              <span className={`absolute -left-[18px] top-4 h-[9px] w-[9px] rounded-full border-2 border-surface ${palette.dot}`} aria-hidden />
              <span className={`mt-[2px] font-mono text-[11px] ${palette.text}`}>
                {node.state === 'normal' ? '●' : node.state === 'suggested_branch' ? '├' : node.state === 'historical_rollback' ? '↶' : '✗'}
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-baseline gap-2">
                  <span className="font-mono text-xs text-ink">{node.version}</span>
                  <span className={`font-mono text-[10px] uppercase tracking-wider ${palette.text}`}>
                    {t(`governance.state_${node.state}`)}
                  </span>
                  <span className="text-[10px] text-faint">{node.proposer}</span>
                  <span className="font-mono text-[10px] text-faint">{node.timestamp}</span>
                </span>
                <span className="mt-1 block truncate text-[11.5px] text-muted">{node.reason || '—'}</span>
              </span>
            </button>
          )
        })}
      </div>
    </div>
  )
}

function NodeDetail({ node }: { node: GovernanceNode }) {
  const { t } = useTranslation()
  const palette = TONE_CLASS[STATE_TONE[node.state] ?? 'neutral']
  return (
    <Panel
      title={t('governance.detail_title')}
      meta={<span className={`font-mono text-[10px] uppercase ${palette.text}`}>{t(`governance.state_${node.state}`)}</span>}
      id="gov-detail"
    >
      <FieldGrid>
        <Field label={t('governance.version')} mono>{node.version}</Field>
        <Field label={t('governance.proposer')} mono>{node.proposer}</Field>
        <Field label={t('governance.source')} mono>{node.source}</Field>
        <Field label={t('governance.direction_check')} mono>{node.direction_check}</Field>
        <Field label={t('governance.verdict')} mono>{node.verdict ?? '—'}</Field>
        <Field label={t('governance.event_count')} mono>{node.event_ids.length}</Field>
      </FieldGrid>
      <div className="mt-4 space-y-3">
        <div>
          <div className="label mb-1">{t('governance.reason')}</div>
          <p className="text-[11.5px] leading-relaxed text-muted">{node.reason || '—'}</p>
          {node.reasons.map((reason, index) => (
            <p key={index} className="text-[11px] leading-relaxed text-faint">· {reason}</p>
          ))}
        </div>
        <div>
          <div className="label mb-1">{t('governance.event_ids')}</div>
          <p className="break-all font-mono text-[10.5px] text-ink-2">{node.event_ids.join(', ') || '—'}</p>
        </div>
        <div>
          <div className="label mb-1">{t('governance.evidence_ids')}</div>
          <p className="break-all font-mono text-[10.5px] text-ink-2">{node.evidence_ids.join(', ') || '—'}</p>
        </div>
        <div>
          <div className="label mb-1">{t('governance.approval_ids')}</div>
          <p className="break-all font-mono text-[10.5px] text-ink-2">{node.approval_ids.join(', ') || '—'}</p>
        </div>
        {node.approvals.length ? (
          <div>
            <div className="label mb-1">{t('governance.approval_records')}</div>
            {node.approvals.map((approval, index) => (
              <p key={index} className="font-mono text-[10.5px] text-ink-2">
                {approval.actor} / {approval.decision} / {approval.kind} / {approval.decided_at || '—'}
              </p>
            ))}
          </div>
        ) : null}
      </div>
    </Panel>
  )
}

export function GovernancePage() {
  const { t } = useTranslation()
  const [goal, setGoal] = useState('')
  const [selected, setSelected] = useState('')
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState('')
  const [form, setForm] = useState({ from: 'v1', to: 'v2', reason: '', actor: 'user', changeId: '' })

  const timeline = useAsync<GovernanceTimeline>(
    () => api.governanceTimeline(goal.trim() || undefined), [goal],
  )
  useLiveEvents(() => timeline.refresh(), {}, [timeline.refresh])

  const nodes = timeline.data?.nodes ?? []
  const active = useMemo(
    () => nodes.find((node) => node.node_id === selected) ?? nodes[0] ?? null,
    [nodes, selected],
  )

  const run = async (action: string) => {
    setBusy(true); setActionError('')
    try {
      const body = action === 'propose'
        ? { action, goal_id: goal.trim() || nodes[0]?.goal_id || '',
            from_version: form.from.trim() || 'v1', to_version: form.to.trim() || 'v2',
            reason: form.reason.trim(), actor: form.actor.trim() || 'ai' }
        : { action, change_id: form.changeId.trim() || active?.approval_ids[0]?.split('#')[0] || '',
            actor: form.actor.trim() || 'user' }
      await api.directionChange(body)
      timeline.refresh()
    } catch (exc) {
      setActionError(exc instanceof ApiError ? exc.message : String(exc))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        kicker={t('governance.kicker')}
        title={t('governance.title')}
        subtitle={t('governance.subtitle')}
        badge={<GitBranch size={13} className="text-accent" />}
      />

      <Panel title={t('governance.filter_title')}>
        <div className="flex flex-wrap items-end gap-3">
          <label className="min-w-[220px] flex-1">
            <span className="label mb-1 block">{t('governance.goal_filter')}</span>
            <Input value={goal} onChange={(e) => setGoal(e.target.value)}
              placeholder={t('governance.goal_placeholder')} data-testid="gov-goal" />
          </label>
          <div className="text-[11px] text-faint">
            {timeline.data ? t('governance.node_count', { count: nodes.length }) : ''}
          </div>
        </div>
      </Panel>

      {timeline.loading ? <p className="text-xs text-muted">{t('common.loading')}</p> : null}
      {timeline.error ? <ErrorState error={timeline.error} onRetry={timeline.refresh} /> : null}

      {!timeline.loading && !timeline.error && nodes.length === 0 ? (
        <Panel><EmptyState icon={<Sparkles size={20} />} title={t('governance.empty_title')} hint={t('governance.empty_hint')} compact /></Panel>
      ) : null}

      {nodes.length ? (
        <div className="grid gap-4 lg:grid-cols-[minmax(320px,1fr)_minmax(360px,1.1fr)]">
          <Panel title={t('governance.timeline_title')} flush bodyClassName="p-4">
            <BranchGraph nodes={nodes} selected={active?.node_id ?? ''} onSelect={setSelected} />
          </Panel>
          <div className="space-y-4">
            {active ? <NodeDetail node={active} /> : null}
            <Panel title={t('governance.change_title')}>
              <div className="grid gap-3 sm:grid-cols-2">
                <label><span className="label mb-1 block">{t('governance.from_version')}</span>
                  <Input value={form.from} onChange={(e) => setForm({ ...form, from: e.target.value })} data-testid="gov-from" /></label>
                <label><span className="label mb-1 block">{t('governance.to_version')}</span>
                  <Input value={form.to} onChange={(e) => setForm({ ...form, to: e.target.value })} data-testid="gov-to" /></label>
                <label className="sm:col-span-2"><span className="label mb-1 block">{t('governance.reason')}</span>
                  <Input value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} data-testid="gov-reason" /></label>
                <label><span className="label mb-1 block">{t('governance.actor')}</span>
                  <Input value={form.actor} onChange={(e) => setForm({ ...form, actor: e.target.value })} data-testid="gov-actor" /></label>
                <label><span className="label mb-1 block">{t('governance.change_id')}</span>
                  <Input value={form.changeId} onChange={(e) => setForm({ ...form, changeId: e.target.value })} placeholder="dc-…" data-testid="gov-change-id" /></label>
              </div>
              <div className="mt-4 flex flex-wrap gap-2">
                <Button variant="primary" loading={busy} onClick={() => run('propose')} data-testid="gov-propose">{t('governance.propose')}</Button>
                <Button loading={busy} onClick={() => run('approve')} data-testid="gov-approve">{t('governance.approve')}</Button>
                <Button loading={busy} onClick={() => run('reject')} data-testid="gov-reject">{t('governance.reject')}</Button>
                <Button variant="danger" loading={busy} onClick={() => run('revert')} data-testid="gov-revert">{t('governance.revert')}</Button>
              </div>
              {actionError ? <p className="mt-2 text-[11px] text-fail" data-testid="gov-action-error">{actionError}</p> : null}
              <p className="mt-2 text-[11px] leading-relaxed text-faint">{t('governance.action_hint')}</p>
            </Panel>
          </div>
        </div>
      ) : null}
    </div>
  )
}
