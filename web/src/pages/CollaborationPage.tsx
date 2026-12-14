import { useMemo, useState } from 'react'
import { ArrowRight, GitBranch, ShieldCheck, Sparkles } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { EmptyState, ErrorState } from '@/components/ui/feedback'
import { Field, FieldGrid } from '@/components/ui/data'
import { PageHeader, Panel } from '@/components/ui/panel'
import { Button, Input } from '@/components/ui/primitives'
import { ApiError, api } from '@/lib/api'
import { useAsync, useLiveEvents } from '@/lib/hooks'
import { TONE_CLASS, type Tone } from '@/lib/tone'
import type {
  CollabConflict,
  CollabRound,
  CollabSession,
  CollabSessionsResponse,
} from '@/lib/types'

const STATE_TONE: Record<string, Tone> = {
  created: 'neutral', running: 'accent', round: 'accent',
  reviewing: 'warn', aggregated: 'accent', done: 'pass',
  failed: 'fail', cancelled: 'neutral',
}

const VERDICT_TONE: Record<string, Tone> = {
  PASS: 'pass', FAIL: 'fail', ERROR: 'error', SKIPPED: 'neutral',
}

function verdictTone(verdict: string | null): Tone {
  return (verdict && VERDICT_TONE[verdict.toUpperCase()]) || 'neutral'
}

function SessionList({ sessions, active, onSelect }: {
  sessions: CollabSession[]
  active: string
  onSelect: (id: string) => void
}) {
  const { t } = useTranslation()
  return (
    <div className="panel self-start overflow-hidden">
      <div className="panel-head">
        <h2 className="label">{t('collab.sessions')}</h2>
        <span className="font-mono text-3xs text-faint">{sessions.length}</span>
      </div>
      <ul className="divide-y divide-line-soft">
        {sessions.map((item) => {
          const tone = TONE_CLASS[STATE_TONE[item.state] ?? 'neutral']
          return (
            <li key={item.session_id}>
              <button
                type="button"
                data-testid={`collab-session-${item.session_id}`}
                onClick={() => onSelect(item.session_id)}
                className={`flex w-full flex-col gap-1 border-l-2 px-3 py-2.5 text-left transition-colors duration-120 ${
                  item.session_id === active
                    ? 'border-accent bg-surface-2'
                    : 'border-transparent hover:bg-surface-2/60'
                }`}
              >
                <span className="line-clamp-2 text-[12px] text-ink-2">{item.goal}</span>
                <span className="flex items-center gap-2 font-mono text-[9.5px] text-faint">
                  <span className={tone.text}>{item.state}</span>
                  <span>{t('collab.rounds', { count: item.rounds.length })}</span>
                </span>
                <span className="truncate font-mono text-[9px] text-faint">
                  {item.session_id}
                </span>
              </button>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function RoundList({ rounds }: { rounds: CollabRound[] }) {
  const { t } = useTranslation()
  if (!rounds.length) {
    return <p className="p-4 text-[11px] text-faint">{t('collab.no_rounds')}</p>
  }
  return (
    <ol className="scroll-area flex-1 space-y-3 p-4">
      {rounds.map((round) => {
        const tone = TONE_CLASS[verdictTone(round.verdict)]
        return (
          <li key={round.index} className="rounded-sm border border-line bg-surface-2 p-3">
            <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
              <span className="font-mono text-[10px] text-faint">#{round.index}</span>
              <span className="font-mono text-[12px] text-ink">{round.role}</span>
              <span className={`rounded-xs border border-line px-1 py-[1px] font-mono text-[9px] uppercase ${tone.text}`}>
                {round.verdict ?? round.state}
              </span>
              <span className="font-mono text-[9px] text-faint">{round.capability}</span>
            </div>
            <p className="mt-1.5 break-all font-mono text-[10px] text-muted">
              {t('collab.evidence')}: {round.evidence_ids.join(', ') || '—'}
            </p>
            {round.task_id ? (
              <p className="mt-0.5 break-all font-mono text-[9.5px] text-faint">
                {t('collab.task')}: {round.task_id}
              </p>
            ) : null}
            {round.handoff_path ? (
              <p className="mt-0.5 break-all font-mono text-[9.5px] text-faint">
                {t('collab.handoff')}: {round.handoff_path}
              </p>
            ) : null}
            {round.reason ? (
              <p className="mt-1 text-[10.5px] leading-relaxed text-warn">{round.reason}</p>
            ) : null}
          </li>
        )
      })}
    </ol>
  )
}

function Conflicts({ conflicts }: { conflicts: CollabConflict[] }) {
  const { t } = useTranslation()
  if (!conflicts.length) {
    return <p className="text-[11px] text-pass">{t('collab.conflict_none')}</p>
  }
  return (
    <div className="space-y-3">
      <p className="text-[10.5px] leading-relaxed text-warn">{t('collab.conflict_hint')}</p>
      {conflicts.map((conflict, idx) => (
        <div key={idx} className="rounded-sm border border-[rgba(244,189,80,.28)] p-2.5">
          {conflict.claims.map((claim, i) => (
            <p key={i} className="font-mono text-[10px] text-ink-2">
              {claim.role}: {claim.verdict ?? '—'} · {claim.evidence_ids.join(', ') || '—'}
            </p>
          ))}
        </div>
      ))}
    </div>
  )
}

export function CollaborationPage() {
  const { t } = useTranslation()
  const [goal, setGoal] = useState('')
  const [roles, setRoles] = useState('verifier,summarizer')
  const [reviewer, setReviewer] = useState('gate')
  const [subject, setSubject] = useState('')
  const [selected, setSelected] = useState('')
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState('')

  const sessions = useAsync<CollabSessionsResponse>(() => api.collabSessions(), [])
  useLiveEvents(() => sessions.refresh(), {}, [sessions.refresh])

  const list = sessions.data?.sessions ?? []
  const active = useMemo(
    () => list.find((s) => s.session_id === selected) ?? list[0] ?? null,
    [list, selected],
  )

  const create = async () => {
    setBusy(true)
    setActionError('')
    try {
      const payload: Record<string, unknown> = {
        goal: goal.trim(),
        roles: roles.split(',').map((r) => r.trim()).filter(Boolean),
        reviewer: reviewer.trim() || 'reviewer',
      }
      if (subject.trim()) payload.subject = subject.trim()
      const response = await api.createCollabSession(payload)
      setSelected(response.session.session_id)
      sessions.refresh()
    } catch (exc) {
      setActionError(exc instanceof ApiError ? exc.message : String(exc))
    } finally {
      setBusy(false)
    }
  }

  const cancel = async () => {
    if (!active) return
    setBusy(true)
    setActionError('')
    try {
      await api.cancelCollabSession(active.session_id)
      sessions.refresh()
    } catch (exc) {
      setActionError(exc instanceof ApiError ? exc.message : String(exc))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        kicker={t('collab.kicker')}
        title={t('collab.title')}
        subtitle={t('collab.subtitle')}
        badge={<GitBranch size={13} className="text-accent" />}
      />

      <Panel title={t('collab.new_session')}>
        <div className="grid gap-3 lg:grid-cols-2">
          <label className="lg:col-span-2">
            <span className="label mb-1 block">{t('collab.goal')}</span>
            <Input value={goal} onChange={(e) => setGoal(e.target.value)}
              placeholder={t('collab.goal_placeholder')} data-testid="collab-goal" />
          </label>
          <label>
            <span className="label mb-1 block">{t('collab.roles')}</span>
            <Input value={roles} onChange={(e) => setRoles(e.target.value)}
              placeholder={t('collab.roles_placeholder')} data-testid="collab-roles" />
          </label>
          <label>
            <span className="label mb-1 block">{t('collab.reviewer')}</span>
            <Input value={reviewer} onChange={(e) => setReviewer(e.target.value)}
              placeholder={t('collab.reviewer_placeholder')} data-testid="collab-reviewer" />
          </label>
          <label className="lg:col-span-2">
            <span className="label mb-1 block">{t('collab.subject')}</span>
            <Input value={subject} onChange={(e) => setSubject(e.target.value)}
              placeholder="/path/to/project" data-testid="collab-subject" />
          </label>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button variant="primary" loading={busy} onClick={create}
            data-testid="collab-create">{t('collab.create')}</Button>
          {active && active.state !== 'cancelled' ? (
            <Button loading={busy} onClick={cancel}
              data-testid="collab-cancel">{t('collab.cancel')}</Button>
          ) : null}
        </div>
        {actionError ? (
          <p className="mt-2 text-[11px] text-fail" data-testid="collab-action-error">
            {actionError}
          </p>
        ) : null}
        <p className="mt-2 text-[10.5px] leading-relaxed text-faint">
          {t('collab.empty_state')}
        </p>
      </Panel>

      {sessions.loading ? <p className="text-xs text-muted">{t('collab.loading')}</p> : null}
      {sessions.error ? (
        <ErrorState error={sessions.error} onRetry={sessions.refresh} />
      ) : null}

      {!sessions.loading && !sessions.error && list.length === 0 ? (
        <Panel>
          <EmptyState icon={<Sparkles size={20} />} title={t('collab.empty_title')}
            hint={t('collab.empty_hint')} compact />
        </Panel>
      ) : null}

      {active ? (
        <div className="grid gap-4 lg:grid-cols-[212px_minmax(0,1fr)_280px]">
          <SessionList sessions={list} active={active.session_id} onSelect={setSelected} />

          <div className="panel flex min-h-[440px] flex-col overflow-hidden">
            <div className="panel-head">
              <h2 className="label truncate">{active.goal}</h2>
              <span className="font-mono text-3xs text-faint">{active.state}</span>
            </div>
            <RoundList rounds={active.rounds} />
          </div>

          <div className="space-y-4">
            <Panel title={t('collab.review')} id="collab-review">
              <FieldGrid>
                <Field label={t('collab.state')} mono>{active.state}</Field>
                <Field label={t('collab.review_dir')} mono>{active.direction_check}</Field>
                <Field label={t('collab.review_verdict')} mono>
                  {active.review_verdict ?? '—'}
                </Field>
                <Field label={t('collab.reviewer')} mono>{active.reviewer}</Field>
              </FieldGrid>
              <p className="mt-3 flex items-center gap-1.5 text-[10.5px] text-faint">
                <ShieldCheck size={11} className="text-pass" />
                {t('collab.self_claim')}: —
              </p>
            </Panel>

            <Panel title={t('collab.handoff_chain')}>
              {active.handoffs.length ? (
                <ul className="space-y-1.5">
                  {active.handoffs.map((h, i) => (
                    <li key={i} className="flex items-center gap-1.5 font-mono text-[10px] text-ink-2">
                      <span>{h.from_role}</span>
                      <ArrowRight size={10} className="text-faint" />
                      <span>{h.to_role}</span>
                      <span className="text-faint">· {h.memory_id}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[11px] text-faint">{t('collab.handoff_none')}</p>
              )}
            </Panel>

            <Panel title={t('collab.conflicts')}>
              <Conflicts conflicts={active.conflicts} />
            </Panel>
          </div>
        </div>
      ) : null}
    </div>
  )
}
