import { useState } from 'react'
import { Archive, Layers, Pin, Scissors, Sparkles, Wand2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Meter, Ring } from '@/components/ui/charts'
import { Code } from '@/components/ui/data'
import { EmptyState } from '@/components/ui/feedback'
import { PageHeader, Panel, Reading } from '@/components/ui/panel'
import { Button } from '@/components/ui/primitives'
import { DemoChip, ReservedChip } from '@/components/ui/status'
import { cn } from '@/lib/cn'

const WINDOW = 32_000

interface Segment {
  id: string
  kind: 'pinned' | 'history' | 'evidence' | 'handoff'
  label: string
  tokens: number
  summary: string
}

/** Illustrative context layout. The page header says so. */
const SEGMENTS: Segment[] = [
  {
    id: 's1',
    kind: 'pinned',
    label: 'task brief',
    tokens: 1_240,
    summary: 'Objective, acceptance criteria, do-not-touch list.',
  },
  {
    id: 's2',
    kind: 'evidence',
    label: 'ev1-3deb1ebde5198d79',
    tokens: 3_180,
    summary: 'Dependency audit JSON, 14 entries, redacted paths.',
  },
  {
    id: 's3',
    kind: 'evidence',
    label: 'ev1-8a1c44d0f2e9b7aa',
    tokens: 2_640,
    summary: 'Scanner stdout, 92 lines.',
  },
  {
    id: 's4',
    kind: 'history',
    label: 'session turns 1–6',
    tokens: 5_960,
    summary: 'Reviewer reasoning, fixer plan, one rejected proposal.',
  },
  {
    id: 's5',
    kind: 'handoff',
    label: 'handoff summary',
    tokens: 1_800,
    summary: 'Single root cause, pinned evidence ids, open question about lockfile.',
  },
]

const KIND_TONE: Record<Segment['kind'], string> = {
  pinned: 'text-accent',
  evidence: 'text-pass',
  history: 'text-muted',
  handoff: 'text-error',
}

const KIND_ICON = {
  pinned: Pin,
  evidence: Archive,
  history: Layers,
  handoff: Sparkles,
}

export function ContextPage() {
  const { t } = useTranslation()
  const [strategy, setStrategy] = useState<'summary' | 'drop' | 'keep'>('summary')

  const used = SEGMENTS.reduce((sum, segment) => sum + segment.tokens, 0)
  const reserved = 4_000
  const remaining = Math.max(0, WINDOW - used - reserved)
  const ratio = used / WINDOW

  return (
    <div className="space-y-5">
      <PageHeader
        kicker={t('context.kicker')}
        title={t('context.title')}
        subtitle={t('context.subtitle')}
        badge={<DemoChip />}
        actions={
          <>
            <Button size="sm" icon={<Scissors size={12} />} disabled title={t('context.compress_disabled')}>
              {t('context.compress')}
            </Button>
            <Button size="sm" variant="primary" icon={<Wand2 size={12} />} disabled title={t('context.extract_disabled')}>
              {t('context.extract')}
            </Button>
          </>
        }
      />

      <div className="flex items-start gap-2.5 rounded-sm border border-[rgba(244,189,80,.24)] bg-[rgba(244,189,80,.05)] px-3.5 py-2.5">
        <span className="mt-1 h-[5px] w-[5px] shrink-0 rounded-full bg-warn" />
        <div>
          <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-warn">
            {t('context.preview_banner')}
          </p>
          <p className="mt-1 text-[11.5px] leading-relaxed text-ink-2">{t('context.preview_note')}</p>
        </div>
      </div>

      <Panel flush>
        <div className="grid grid-cols-2 divide-line lg:grid-cols-[repeat(3,minmax(0,1fr))_auto] lg:divide-x">
          <Reading label={t('context.window')} value={WINDOW.toLocaleString()} unit="tokens" />
          <Reading
            label={t('context.used')}
            value={used.toLocaleString()}
            unit="tokens"
            hint={`${Math.round(ratio * 100)}%`}
          />
          <Reading label={t('context.remaining')} value={remaining.toLocaleString()} unit="tokens" />
          <div className="flex items-center gap-3 px-4 py-3">
            <Ring value={used} max={WINDOW} size={44} stroke={3.5} tone={ratio > 0.8 ? 'warn' : 'accent'} />
            <div className="font-mono text-[9.5px] leading-relaxed text-faint">
              <div>{t('context.reserved_output')}</div>
              <div className="text-ink-2">{reserved.toLocaleString()} tokens</div>
            </div>
          </div>
        </div>
        <div className="border-t border-line px-4 py-3">
          <div className="mb-2 flex items-center justify-between font-mono text-[9.5px] text-faint">
            <span>0</span>
            <span>{WINDOW.toLocaleString()} tokens</span>
          </div>
          <div className="flex gap-[2px]" style={{ height: 8 }}>
            {SEGMENTS.map((segment) => (
              <div
                key={segment.id}
                title={`${segment.label}: ${segment.tokens.toLocaleString()} tokens`}
                className={cn(
                  'rounded-xs',
                  segment.kind === 'pinned' && 'bg-accent',
                  segment.kind === 'evidence' && 'bg-pass',
                  segment.kind === 'history' && 'bg-line-hard',
                  segment.kind === 'handoff' && 'bg-error',
                )}
                style={{ flexGrow: segment.tokens, flexBasis: 0 }}
              />
            ))}
            <div className="rounded-xs bg-surface-4" style={{ flexGrow: reserved, flexBasis: 0 }} />
            <div
              className="rounded-xs border border-dashed border-line"
              style={{ flexGrow: Math.max(1, remaining), flexBasis: 0 }}
            />
          </div>
        </div>
      </Panel>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-[13px] uppercase tracking-[0.10em] text-ink-2">{t('context.segments')}</h2>
            <span className="font-mono text-[10px] text-faint">{SEGMENTS.length}</span>
          </div>
          <div className="panel overflow-hidden">
            <ul className="divide-y divide-line-soft">
              {SEGMENTS.map((segment) => {
                const Icon = KIND_ICON[segment.kind]
                return (
                  <li key={segment.id} className="flex items-start gap-3 px-3.5 py-2.5">
                    <Icon size={13} className={cn('mt-0.5 shrink-0', KIND_TONE[segment.kind])} aria-hidden />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-baseline gap-2">
                        <span className="truncate font-mono text-[11px] text-ink-2">{segment.label}</span>
                        <span className="ml-auto shrink-0 font-mono text-[9.5px] tabular-nums text-faint">
                          {segment.tokens.toLocaleString()}
                        </span>
                      </div>
                      <p className="mt-0.5 truncate text-[11px] text-faint">{segment.summary}</p>
                      <div className="mt-1.5">
                        <Meter
                          value={segment.tokens}
                          max={WINDOW}
                          height={3}
                          tone={
                            segment.kind === 'pinned'
                              ? 'accent'
                              : segment.kind === 'evidence'
                                ? 'pass'
                                : segment.kind === 'handoff'
                                  ? 'error'
                                  : 'skip'
                          }
                        />
                      </div>
                    </div>
                    <span className="shrink-0 rounded-xs border border-line px-1.5 py-[1px] font-mono text-[8.5px] uppercase tracking-[0.06em] text-faint">
                      {t(`context.segment_${segment.kind}`)}
                    </span>
                  </li>
                )
              })}
            </ul>
          </div>
        </div>

        <div className="space-y-4">
          <Panel title={t('context.strategy')} meta={<ReservedChip />}>
            <div className="space-y-1.5">
              {([
                ['summary', t('context.strategy_summary')],
                ['drop', t('context.strategy_drop')],
                ['keep', t('context.strategy_keep')],
              ] as const).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => setStrategy(id)}
                  className={cn(
                    'flex w-full items-center gap-2 rounded-sm border px-2.5 py-1.5 text-left text-[11.5px] transition-colors duration-120',
                    strategy === id
                      ? 'border-[rgba(78,224,200,.4)] bg-accent-soft text-ink'
                      : 'border-line bg-surface-2 text-muted hover:border-line-hard hover:text-ink-2',
                  )}
                >
                  <span
                    className={cn(
                      'h-2.5 w-2.5 shrink-0 rounded-full border',
                      strategy === id ? 'border-accent bg-accent/40' : 'border-line-hard',
                    )}
                  />
                  {label}
                </button>
              ))}
            </div>
            <p className="mt-2.5 text-[10.5px] leading-relaxed text-faint">{t('context.compress_disabled')}</p>
            <div className="mt-2.5 border-t border-line pt-2.5">
              <Button size="sm" className="w-full" disabled>
                {t('context.transfer')}
              </Button>
              <p className="mt-1.5 text-[10px] text-faint">{t('context.transfer_disabled')}</p>
            </div>
          </Panel>

          <Panel title={t('context.history')}>
            <EmptyState compact title={t('context.history_empty')} />
          </Panel>

          <div className="rounded-sm border border-line bg-surface-2 px-3 py-2">
            <Code className="!whitespace-normal !text-[10px] leading-relaxed">
              context window 32k · pinned never dropped · evidence keeps its hash
            </Code>
          </div>
        </div>
      </div>
    </div>
  )
}
