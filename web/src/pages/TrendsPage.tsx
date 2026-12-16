import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { FolderOpen, TrendingUp } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { DataTable, TBody, Td, THead, Th, Tr } from '@/components/ui/data'
import { EmptyState, ErrorState } from '@/components/ui/feedback'
import { PageHeader, Panel } from '@/components/ui/panel'
import { Button } from '@/components/ui/primitives'
import { Legend, Meter, Spectrum } from '@/components/ui/charts'
import { ApiError, api, localDataPath } from '@/lib/api'
import { cn } from '@/lib/cn'
import { formatDateTime } from '@/lib/format'
import { TONE_HEX, type Tone } from '@/lib/tone'
import type { TrendsDocument } from '@/lib/types'

const SCHEMA = 'openproof.trends/1.0'
const SEVERITY_TONE: Record<string, Tone> = {
  INFO: 'neutral',
  LOW: 'accent',
  MEDIUM: 'warn',
  HIGH: 'fail',
  CRITICAL: 'error',
}
const SEVERITY_ORDER = ['INFO', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL']

function isTrendDocument(value: unknown): value is TrendsDocument {
  if (!value || typeof value !== 'object') return false
  const doc = value as Partial<TrendsDocument>
  return doc.schema === SCHEMA
    && Array.isArray(doc.timeline)
    && Array.isArray(doc.rules_top)
    && Array.isArray(doc.targets)
    && Boolean(doc.severity_distribution)
}

export function TrendsPage() {
  const { t, i18n } = useTranslation()
  const [params] = useSearchParams()
  const dataPath = useMemo(() => localDataPath(params.get('data')), [params])
  const [doc, setDoc] = useState<TrendsDocument | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [loading, setLoading] = useState(false)
  const [source, setSource] = useState('')
  const fileRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (!dataPath) return
    let active = true
    setLoading(true)
    setError(null)
    api.localJson(dataPath)
      .then((value) => {
        if (!active) return
        if (!isTrendDocument(value)) {
          throw new ApiError(0, 'trends_schema', `expected ${SCHEMA}`)
        }
        setDoc(value)
        setSource(dataPath)
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof ApiError
          ? cause : new ApiError(0, 'trends_load', String(cause)))
      })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [dataPath])

  async function onFile(file: File | undefined) {
    if (!file) return
    setLoading(true)
    setError(null)
    try {
      const value: unknown = JSON.parse(await file.text())
      if (!isTrendDocument(value)) {
        throw new ApiError(0, 'trends_schema', `expected ${SCHEMA}`)
      }
      setDoc(value)
      setSource(file.name)
    } catch (cause) {
      setError(cause instanceof ApiError
        ? cause : new ApiError(0, 'trends_invalid', String(cause)))
    } finally {
      setLoading(false)
    }
  }

  const total = useMemo(() => Object.values(doc?.severity_distribution ?? {})
    .reduce((sum, value) => sum + (Number(value) || 0), 0), [doc])
  const gateBlocks = useMemo(() => (doc?.timeline ?? [])
    .filter((item) => item.gate.code !== 0).length, [doc])
  const peak = useMemo(() => Math.max(1, ...(doc?.timeline ?? [])
    .map((item) => item.finding_count)), [doc])

  const points = useMemo(() => {
    const items = doc?.timeline ?? []
    const width = 700
    const height = 150
    return items.map((item, index) => {
      const x = items.length === 1 ? width / 2 : (index / (items.length - 1)) * width
      const y = height - (item.finding_count / peak) * (height - 18) - 9
      return { x: x + 10, y, item }
    })
  }, [doc, peak])

  const loadButton = (
    <>
      <input
        ref={fileRef}
        type="file"
        accept="application/json,.json"
        className="hidden"
        onChange={(event) => {
          void onFile(event.target.files?.[0])
          event.target.value = ''
        }}
      />
      <Button size="sm" loading={loading} icon={<FolderOpen size={13} />}
        onClick={() => fileRef.current?.click()}>
        {t('trends.load')}
      </Button>
    </>
  )

  return (
    <div className="space-y-5">
      <PageHeader
        kicker={t('trends.kicker')}
        title={t('trends.title')}
        subtitle={t('trends.subtitle')}
        actions={loadButton}
        badge={doc ? <span className="font-mono text-[10px] text-faint">{source}</span> : null}
      />

      {error ? <ErrorState error={error} onRetry={() => fileRef.current?.click()} /> : null}

      {!doc && !error && !loading ? (
        <EmptyState
          icon={<TrendingUp size={22} strokeWidth={1.4} />}
          title={t('trends.empty_title')}
          hint={t('trends.empty_hint')}
        />
      ) : null}

      {doc ? (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              [t('trends.records'), String(doc.source_count)],
              [t('trends.findings'), String(total)],
              [t('trends.rules'), String(doc.rules_top.length)],
              [t('trends.skipped'), String(doc.skipped_records)],
            ].map(([label, value]) => (
              <div key={label} className="panel px-3.5 py-2.5">
                <div className="kicker">{label}</div>
                <div className="mt-1 font-mono text-[19px] tabular-nums text-ink">{value}</div>
              </div>
            ))}
          </div>

          <Panel title={t('trends.timeline_title')}
            meta={`${doc.timeline.length} · ${t('trends.gate_blocks', { count: gateBlocks })}`}>
            {doc.timeline.length === 0 ? (
              <EmptyState compact title={t('trends.timeline_empty')} />
            ) : (
              <div className="p-3">
                <svg viewBox="0 0 720 180" className="h-[190px] w-full" role="img"
                  aria-label={t('trends.timeline_title')}>
                  <line x1="10" y1="159" x2="710" y2="159" stroke="rgba(150,172,200,.2)" />
                  {points.length > 1 ? (
                    <polyline points={points.map((p) => `${p.x},${p.y}`).join(' ')}
                      fill="none" stroke={TONE_HEX.accent}
                      strokeWidth="2" />
                  ) : null}
                  {points.map((point) => (
                    <g key={point.item.record_id}>
                      <circle cx={point.x} cy={point.y} r="4"
                        fill={point.item.gate.code === 0 ? '#45d195' : '#ff6b74'} />
                      <title>{`${point.item.target.label} · ${point.item.finding_count}`}</title>
                    </g>
                  ))}
                </svg>
                <div className="flex flex-wrap gap-x-4 gap-y-1 pt-1">
                  {doc.timeline.slice(-8).map((item) => (
                    <span key={item.record_id} className="font-mono text-[10px] text-faint">
                      {formatDateTime(item.recorded_at, i18n.language)} · {item.target.label}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </Panel>

          <div className="grid gap-4 lg:grid-cols-2">
            <Panel title={t('trends.severity_title')}>
              <div className="space-y-3 p-3.5">
                <Spectrum segments={SEVERITY_ORDER
                  .filter((level) => (doc.severity_distribution[level] ?? 0) > 0)
                  .map((level) => ({
                    tone: SEVERITY_TONE[level],
                    value: doc.severity_distribution[level] ?? 0,
                    label: level,
                  }))} />
                <Legend items={SEVERITY_ORDER.map((level) => ({
                  tone: SEVERITY_TONE[level],
                  label: level,
                  value: doc.severity_distribution[level] ?? 0,
                }))} />
              </div>
            </Panel>

            <Panel title={t('trends.rules_title')} meta={t('trends.rules_meta')}>
              {doc.rules_top.length === 0 ? (
                <EmptyState compact title={t('trends.rules_empty')} />
              ) : (
                <div className="space-y-2.5 p-3.5">
                  {doc.rules_top.map((rule) => (
                    <div key={rule.rule_id}>
                      <div className="flex justify-between gap-2">
                        <span className="truncate font-mono text-[11px] text-ink-2"
                          title={rule.rule_id}>{rule.rule_id}</span>
                        <span className="font-mono text-[11px] tabular-nums text-muted">
                          {rule.count}
                        </span>
                      </div>
                      <Meter value={rule.count}
                        max={Math.max(1, doc.rules_top[0]?.count ?? 1)} tone="warn" />
                    </div>
                  ))}
                </div>
              )}
            </Panel>
          </div>

          <Panel title={t('trends.targets_title')} flush>
            {doc.targets.length === 0 ? (
              <EmptyState compact title={t('trends.targets_empty')} />
            ) : (
              <DataTable>
                <THead>
                  <Th>{t('trends.col_target')}</Th>
                  <Th align="right">{t('trends.col_scans')}</Th>
                  <Th align="right">{t('trends.col_first')}</Th>
                  <Th align="right">{t('trends.col_last')}</Th>
                  <Th align="right">{t('trends.col_delta')}</Th>
                  <Th align="right">{t('trends.col_gate')}</Th>
                </THead>
                <TBody>
                  {doc.targets.map((target) => (
                    <Tr key={`${target.id}:${target.fingerprint}`}>
                      <Td>
                        <div className="truncate text-ink-2" title={target.label}>{target.label}</div>
                        <div className="font-mono text-[9.5px] text-faint">
                          {target.id} · {target.fingerprint}
                        </div>
                      </Td>
                      <Td align="right" mono>{target.scans}</Td>
                      <Td align="right" mono>{target.first_finding_count}</Td>
                      <Td align="right" mono>{target.last_finding_count}</Td>
                      <Td align="right" mono
                        className={cn(target.delta > 0 ? 'text-fail'
                          : target.delta < 0 ? 'text-pass' : 'text-faint')}>
                        {target.delta > 0 ? `+${target.delta}` : target.delta}
                      </Td>
                      <Td align="right" mono>{target.last_gate_label}</Td>
                    </Tr>
                  ))}
                </TBody>
              </DataTable>
            )}
          </Panel>

          <p className="border-t border-line pt-3 font-mono text-[10px] text-faint">
            {doc.notes.join(' ')}
          </p>
        </>
      ) : null}
    </div>
  )
}
