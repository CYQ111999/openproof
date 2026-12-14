import { useState } from 'react'
import { ArrowRight, CircleCheck, ShieldAlert, Sparkles } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { DataTable, TBody, Td, THead, Th, Tr } from '@/components/ui/data'
import { ToneDot, VerdictChip } from '@/components/ui/status'
import { PageHeader, Panel } from '@/components/ui/panel'
import { Button, Textarea } from '@/components/ui/primitives'
import { ApiError, api } from '@/lib/api'
import type { Plan, PlanRun } from '@/lib/types'

function PlanPreview({ plan, run, onConfirm, onCancel, busy, error }: {
  plan: Plan
  run: PlanRun | null
  onConfirm: () => void
  onCancel: () => void
  busy: boolean
  error: string
}) {
  const { t } = useTranslation()
  return (
    <div className="space-y-4">
      <Panel title={t('goal.plan_title')} meta={<span className="font-mono text-3xs text-faint">{plan.plan_id}</span>}>
        <div className="mb-3 flex flex-wrap items-center gap-3 text-[11px] text-muted">
          <span className="font-mono text-faint">{t('goal.goal_id')}:</span>
          <span className="font-mono text-ink-2">{plan.goal_id}</span>
          <span className="font-mono text-faint">{t('goal.version')}:</span>
          <span className="font-mono text-ink-2">{plan.direction_version}</span>
          <span className="font-mono text-faint">{t('goal.risk')}:</span>
          <span className="inline-flex items-center gap-1.5">
            <ToneDot tone={plan.risk_level === 'high' ? 'fail' : 'pass'} />
            {t(`goal.risk_${plan.risk_level}`)}
          </span>
          {plan.needs_approval ? (
            <span className="inline-flex items-center gap-1 text-warn"><ShieldAlert size={12} />{t('goal.needs_approval')}</span>
          ) : null}
        </div>
        <DataTable>
          <THead>
            <tr>
              <Th width={60}>#</Th>
              <Th>{t('goal.step_tool')}</Th>
              <Th>{t('goal.step_path')}</Th>
              <Th>{t('goal.step_expected')}</Th>
              <Th>{t('goal.step_risk')}</Th>
            </tr>
          </THead>
          <TBody>
            {plan.steps.map((step) => (
              <Tr key={step.step_id}>
                <Td mono muted>{step.step_id}</Td>
                <Td mono>{step.tool}</Td>
                <Td mono muted>{step.path}</Td>
                <Td>{step.expected}</Td>
                <Td>
                  <span className="inline-flex items-center gap-1.5">
                    <ToneDot tone={step.needs_approval ? 'warn' : 'pass'} />
                    {step.needs_approval ? t('goal.step_confirm') : t('goal.step_ready')}
                  </span>
                </Td>
              </Tr>
            ))}
          </TBody>
        </DataTable>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <Button variant="primary" icon={<ArrowRight size={13} />} loading={busy} onClick={onConfirm}>
            {plan.needs_approval ? t('goal.confirm_run') : t('goal.run')}
          </Button>
          <Button variant="ghost" onClick={onCancel} disabled={busy}>{t('goal.cancel')}</Button>
          {error ? <span className="text-[11px] text-fail">{error}</span> : null}
        </div>
        <p className="mt-2.5 text-[11px] leading-relaxed text-faint">{t('goal.confirm_hint')}</p>
      </Panel>

      {run ? (
        <Panel title={t('goal.result_title')} meta={<VerdictChip verdict={run.verdict as Parameters<typeof VerdictChip>[0]['verdict']} />}>
          <div className="space-y-1.5 text-[11px] text-muted">
            <div><span className="font-mono text-faint">{t('goal.run_id')}:</span> <span className="font-mono text-ink-2">{run.run_id}</span></div>
            <div><span className="font-mono text-faint">{t('goal.direction')}:</span> <span className="font-mono text-ink-2">{run.direction?.state ?? 'unchecked'}</span></div>
            <div><span className="font-mono text-faint">{t('goal.evidence_checked')}:</span> <span className="font-mono text-ink-2">{run.evidence_checked?.length ?? 0}</span></div>
            {run.skipped?.map((s) => (
              <div key={s.step_id} className="text-warn">[{s.step_id}] {s.tool}: {s.reason}</div>
            ))}
          </div>
        </Panel>
      ) : null}
    </div>
  )
}

export function GoalPage() {
  const { t } = useTranslation()
  const [text, setText] = useState('')
  const [plan, setPlan] = useState<Plan | null>(null)
  const [run, setRun] = useState<PlanRun | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const generate = async () => {
    setBusy(true); setError(''); setRun(null)
    try {
      const response = await api.createPlan(text)
      setPlan(response.plan)
    } catch (exc) {
      setError(exc instanceof ApiError ? exc.message : String(exc))
    } finally {
      setBusy(false)
    }
  }

  const confirm = async () => {
    if (!plan) return
    setBusy(true); setError('')
    try {
      const response = await api.runFromPlan(plan, true)
      setRun(response.run)
    } catch (exc) {
      setError(exc instanceof ApiError ? exc.message : String(exc))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        kicker={t('goal.kicker')}
        title={t('goal.title')}
        subtitle={t('goal.subtitle')}
        badge={<Sparkles size={13} className="text-accent" />}
      />

      <Panel title={t('goal.input_title')}>
        <Textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={t('goal.input_placeholder')}
          rows={3}
          data-testid="goal-text"
        />
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Button variant="primary" icon={<ArrowRight size={13} />} loading={busy} disabled={!text.trim()} onClick={generate} data-testid="goal-generate">
            {t('goal.generate')}
          </Button>
          {plan ? <span className="inline-flex items-center gap-1 text-[11px] text-pass"><CircleCheck size={12} />{t('goal.plan_ready')}</span> : null}
          {error && !plan ? <span className="text-[11px] text-fail">{error}</span> : null}
        </div>
      </Panel>

      {plan ? (
        <PlanPreview
          plan={plan}
          run={run}
          onConfirm={confirm}
          onCancel={() => { setPlan(null); setRun(null); setError('') }}
          busy={busy}
          error={error}
        />
      ) : null}
    </div>
  )
}
