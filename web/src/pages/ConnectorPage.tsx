import { useState } from 'react'
import {
  CheckCircle2,
  Download,
  FileCode2,
  PlugZap,
  RefreshCw,
  Server,
  XCircle,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Code, Field, FieldGrid } from '@/components/ui/data'
import { EmptyState, ErrorState } from '@/components/ui/feedback'
import { PageHeader, Panel } from '@/components/ui/panel'
import { Button } from '@/components/ui/primitives'
import { api } from '@/lib/api'
import { useAsync } from '@/lib/hooks'
import type {
  ConnectorInfo,
  ConnectorInvite,
  ConnectorVerify,
  McpDiscovery,
} from '@/lib/types'

/** Download a generated invite as a real .md file from its returned content. */
function downloadInvite(invite: ConnectorInvite) {
  const blob = new Blob([invite.content], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `openproof-${invite.connector_id}-invite.md`
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}

function StatusChip({ result, id }: { result: ConnectorVerify | null; id?: string }) {
  const { t } = useTranslation()
  if (!result) return null
  const ok = result.connected
  return (
    <span
      id={id}
      className={`inline-flex items-center gap-1.5 rounded-sm border px-2 py-1 font-mono text-3xs ${
        ok
          ? 'border-[rgba(78,224,200,.28)] text-pass'
          : 'border-[rgba(255,107,116,.28)] text-fail'
      }`}
    >
      {ok ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
      {ok ? t('connectors.connected') : t('connectors.not_connected')}
    </span>
  )
}

function ConnectorCard({
  info,
  discovery,
  verify,
  onVerify,
}: {
  info: ConnectorInfo
  discovery: McpDiscovery | null
  verify: ConnectorVerify | null
  onVerify: () => void
}) {
  const { t } = useTranslation()
  const [transport, setTransport] = useState('stdio')
  const [invite, setInvite] = useState<ConnectorInvite | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const generate = async () => {
    setBusy(true)
    setError('')
    try {
      const value = await api.connectorInvite({
        connector_id: info.connector_id,
        transport,
      })
      setInvite(value)
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc))
    } finally {
      setBusy(false)
    }
  }

  const transports = info.transports.map((x) => (
    <button
      key={x}
      type="button"
      onClick={() => { setTransport(x); setInvite(null) }}
      className={`rounded-xs border px-2 py-1 font-mono text-3xs transition-colors ${
        transport === x
          ? 'border-accent/40 text-accent'
          : 'border-line text-faint hover:text-ink-2'
      }`}
    >
      {x === 'stdio' ? t('connectors.stdio') : t('connectors.http')}
    </button>
  ))

  return (
    <Panel
      id={`connector-${info.connector_id}`}
      title={<span className="flex items-center gap-2"><PlugZap size={13} className="text-accent" />{info.name}</span>}
      meta={info.connector_id}
    >
      <p className="text-[12px] leading-relaxed text-muted">{info.description}</p>
      <FieldGrid className="mt-3">
        <Field label={t('connectors.transport')}>
          <div className="flex gap-1.5">{transports}</div>
        </Field>
        <Field label={t('connectors.trust')}>
          <span className="font-mono text-[11px] text-ink-2">{info.trust}</span>
        </Field>
      </FieldGrid>

      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3">
        <StatusChip result={verify} id="connector-status" />
        <Button size="sm" icon={<RefreshCw size={12} />} onClick={onVerify}>
          {t('connectors.check')}
        </Button>
        <Button
          size="sm"
          variant="primary"
          icon={<FileCode2 size={12} />}
          loading={busy}
          onClick={generate}
        >
          {busy ? t('connectors.generating') : t('connectors.generate')}
        </Button>
        {invite ? (
          <Button
            size="sm"
            icon={<Download size={12} />}
            onClick={() => downloadInvite(invite)}
          >
            {t('connectors.download')}
          </Button>
        ) : null}
      </div>

      {error ? <p className="mt-2 font-mono text-3xs text-fail">{error}</p> : null}

      {invite ? (
        <div className="mt-4 space-y-2 border-t border-line pt-3">
          <FieldGrid>
            <Field label={t('connectors.platform')}>
              <Code className="max-w-full truncate">{invite.platform_url}</Code>
            </Field>
            <Field label={t('connectors.health')}>
              <Code className="max-w-full truncate">{invite.health_url}</Code>
            </Field>
          </FieldGrid>
          <p className="text-[11.5px] leading-relaxed text-faint">{t('connectors.guidance')}</p>
          <details className="group">
            <summary className="cursor-pointer font-mono text-3xs text-faint hover:text-ink-2">
              {t('connectors.preview')}
            </summary>
            <pre className="mt-2 max-h-72 overflow-auto rounded-sm border border-line bg-surface-2 p-3 font-mono text-3xs leading-relaxed text-ink-2">
              {invite.content}
            </pre>
          </details>
        </div>
      ) : null}

      {discovery ? (
        <div className="mt-4 border-t border-line pt-3">
          <div className="mb-1.5 font-mono text-3xs uppercase tracking-wider text-faint">
            {t('connectors.mcp_tools')} · {t('connectors.protocol')} {discovery.protocol_version}
          </div>
          {discovery.tools.length === 0 ? (
            <div className="text-[11.5px] text-faint">{t('connectors.no_tools')}</div>
          ) : (
            <div className="flex flex-wrap gap-1.5">
              {discovery.tools.map((tool) => (
                <span key={tool.name} title={tool.description}>
                  <Code>{tool.name}</Code>
                </span>
              ))}
            </div>
          )}
        </div>
      ) : null}
    </Panel>
  )
}

export function ConnectorPage() {
  const { t } = useTranslation()
  const connectors = useAsync(() => api.connectors(), [])
  const discovery = useAsync(() => api.mcpDiscovery(), [])
  const [verify, setVerify] = useState<ConnectorVerify | null>(null)
  const [checking, setChecking] = useState(false)
  const [verifyError, setVerifyError] = useState('')

  const runVerify = async () => {
    setChecking(true)
    setVerifyError('')
    try {
      setVerify(await api.connectorVerify())
    } catch (exc) {
      setVerify(null)
      setVerifyError(exc instanceof Error ? exc.message : String(exc))
    } finally {
      setChecking(false)
    }
  }

  const items = connectors.data?.connectors ?? []

  return (
    <div className="space-y-5">
      <PageHeader
        kicker={t('connectors.kicker')}
        title={t('connectors.title')}
        subtitle={t('connectors.subtitle')}
        badge={verify ? <StatusChip result={verify} /> : undefined}
        actions={
          <Button
            size="sm"
            icon={<CheckCircle2 size={12} />}
            loading={checking}
            onClick={runVerify}
          >
            {checking ? t('connectors.checking') : t('connectors.check')}
          </Button>
        }
      />

      {connectors.error ? (
        <Panel><ErrorState error={connectors.error} onRetry={connectors.refresh} /></Panel>
      ) : connectors.loading && !connectors.data ? (
        <Panel><div className="p-4 font-mono text-3xs text-faint">{t('connectors.loading')}</div></Panel>
      ) : items.length === 0 ? (
        <Panel>
          <EmptyState
            icon={<Server size={20} strokeWidth={1.4} />}
            title={t('connectors.empty_title')}
            hint={t('connectors.empty_hint')}
          />
        </Panel>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {items.map((info) => (
            <ConnectorCard
              key={info.connector_id}
              info={info}
              discovery={discovery.data}
              verify={verify}
              onVerify={runVerify}
            />
          ))}
        </div>
      )}

      {verifyError ? <p className="font-mono text-3xs text-fail">{verifyError}</p> : null}
    </div>
  )
}
