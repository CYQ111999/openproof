import { useState } from 'react'
import {
  CheckCircle2,
  Download,
  Eye,
  FileCode2,
  PlugZap,
  RefreshCw,
  Server,
  X,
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
  McpCallRecord,
  McpCallsResponse,
  McpDiscovery,
  McpSessionRecord,
  McpSessionsResponse,
} from '@/lib/types'

/** Download a generated invite as a real .md file from its returned content. */
function downloadInvite(invite: ConnectorInvite) {
  const blob = new Blob([invite.content], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `openproof-${invite.connector_id}-invite${invite.portable ? '-portable' : ''}.md`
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
      title={`transport=${result.transport}`}
      className={`inline-flex items-center gap-1.5 rounded-sm border px-2 py-1 font-mono text-3xs ${
        ok
          ? 'border-[rgba(78,224,200,.28)] text-pass'
          : 'border-[rgba(255,107,116,.28)] text-fail'
      }`}
    >
      {ok ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
      {ok ? t('connectors.connected') : t('connectors.not_connected')}
      <span className="text-faint">{result.transport}</span>
    </span>
  )
}

function ConnectorCard({
  info,
  discovery,
  verify,
  transport,
  onTransportChange,
  onVerify,
}: {
  info: ConnectorInfo
  discovery: McpDiscovery | null
  verify: ConnectorVerify | null
  transport: string
  onTransportChange: (value: string) => void
  onVerify: () => void
}) {
  const { t } = useTranslation()
  const [invite, setInvite] = useState<ConnectorInvite | null>(null)
  const [busy, setBusy] = useState(false)
  const [portableBusy, setPortableBusy] = useState(false)
  const [portableDone, setPortableDone] = useState(false)
  const [error, setError] = useState('')

  const generate = async (requested: 'exact' | 'portable' = 'exact') => {
    if (requested === 'portable') setPortableBusy(true)
    else setBusy(true)
    setError('')
    try {
      const value = await api.connectorInvite({
        connector_id: info.connector_id,
        transport,
        portable: requested === 'portable',
      })
      if (requested === 'portable') {
        downloadInvite(value)
        setPortableDone(true)
      } else {
        setInvite(value)
      }
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc))
    } finally {
      setBusy(false)
      setPortableBusy(false)
    }
  }

  const transports = info.transports.map((x) => (
    <button
      key={x}
      type="button"
      onClick={() => { onTransportChange(x); setInvite(null) }}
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
          onClick={() => generate()}
        >
          {busy ? t('connectors.generating') : t('connectors.generate')}
        </Button>
        <Button
          size="sm"
          id="connector-download-portable"
          icon={<Download size={12} />}
          loading={portableBusy}
          onClick={() => generate('portable')}
        >
          {portableBusy ? t('connectors.portable_downloading') : t('connectors.download_portable')}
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
      {portableDone ? (
        <p id="connector-portable-note" className="mt-2 font-mono text-3xs text-faint">
          {t('connectors.portable_note')}
        </p>
      ) : null}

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

function clientText(t: (key: string) => string, name: string, version: string) {
  const label = name && name !== 'unattributed'
    ? name
    : t('connectors.client_unattributed')
  return version ? `${label} ${version}` : label
}

function McpSessionsPanel({
  state,
  refreshing,
  onRefresh,
  activeSession,
  onViewCalls,
}: {
  state: McpSessionsResponse | null
  refreshing: boolean
  onRefresh: () => void
  activeSession: string
  onViewCalls: (sessionId: string) => void
}) {
  const { t } = useTranslation()
  const sessions: McpSessionRecord[] = state?.sessions ?? []
  const columns = [
    t('connectors.sessions_col_session'),
    t('connectors.sessions_col_client'),
    t('connectors.sessions_col_transport'),
    t('connectors.sessions_col_started'),
    t('connectors.sessions_col_calls'),
    t('connectors.sessions_col_actions'),
  ]

  return (
    <Panel
      id="mcp-sessions"
      title={<span className="flex items-center gap-2"><Server size={13} className="text-accent" />{t('connectors.sessions_title')}</span>}
      meta={`${sessions.length}`}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="max-w-[68ch] text-[11.5px] leading-relaxed text-faint">{t('connectors.sessions_note')}</p>
        <Button
          id="sessions-refresh"
          size="sm"
          icon={<RefreshCw size={12} />}
          loading={refreshing}
          onClick={onRefresh}
        >
          {refreshing ? t('connectors.calls_refreshing') : t('connectors.sessions_refresh')}
        </Button>
      </div>
      {sessions.length === 0 ? (
        <div className="mt-3">
          <EmptyState
            icon={<Server size={20} strokeWidth={1.4} />}
            title={t('connectors.sessions_empty_title')}
            hint={t('connectors.sessions_empty_hint')}
          />
        </div>
      ) : (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full border-collapse font-mono text-3xs">
            <thead>
              <tr className="text-faint">
                {columns.map((column) => (
                  <th key={column} className="border-b border-line px-2 py-1.5 text-left font-normal">
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {sessions.map((session) => (
                <tr key={session.session_id || `${session.sequence}`} className="text-ink-2">
                  <td className="border-b border-line/60 px-2 py-1.5" title={session.session_id}>
                    {session.session_id ? `${session.session_id.slice(0, 12)}…` : '—'}
                  </td>
                  <td className="border-b border-line/60 px-2 py-1.5">
                    {clientText(t, session.client_name, session.client_version)}
                  </td>
                  <td className="border-b border-line/60 px-2 py-1.5">{session.transport}</td>
                  <td className="border-b border-line/60 px-2 py-1.5">
                    {session.started_at ? new Date(session.started_at).toLocaleString() : '—'}
                  </td>
                  <td className="border-b border-line/60 px-2 py-1.5">{session.call_count}</td>
                  <td className="border-b border-line/60 px-2 py-1.5">
                    <Button
                      id={session.session_id ? `session-calls-${session.session_id}` : undefined}
                      size="sm"
                      variant={activeSession === session.session_id ? 'primary' : 'secondary'}
                      icon={<Eye size={12} />}
                      disabled={!session.session_id}
                      onClick={() => onViewCalls(session.session_id)}
                    >
                      {t('connectors.sessions_view_calls')}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}

function McpCallsPanel({
  state,
  refreshing,
  onRefresh,
  activeSession,
  onClearSession,
  onSelectTask,
}: {
  state: McpCallsResponse | null
  refreshing: boolean
  onRefresh: () => void
  activeSession: string
  onClearSession: () => void
  onSelectTask: (taskId: string) => void
}) {
  const { t } = useTranslation()
  const calls: McpCallRecord[] = state?.calls ?? []
  const columns = [
    t('connectors.calls_col_time'),
    t('connectors.calls_col_tool'),
    t('connectors.calls_col_verdict'),
    t('connectors.calls_col_task'),
    t('connectors.calls_col_evidence'),
    t('connectors.calls_col_session'),
    t('connectors.calls_col_source'),
    t('connectors.calls_col_transport'),
  ]

  return (
    <Panel
      id="mcp-calls"
      title={<span className="flex items-center gap-2"><Server size={13} className="text-accent" />{t('connectors.calls_title')}</span>}
      meta={`${calls.length}`}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="max-w-[68ch] text-[11.5px] leading-relaxed text-faint">{t('connectors.calls_note')}</p>
        <Button
          id="calls-refresh"
          size="sm"
          icon={<RefreshCw size={12} />}
          loading={refreshing}
          onClick={onRefresh}
        >
          {refreshing ? t('connectors.calls_refreshing') : t('connectors.calls_refresh')}
        </Button>
      </div>
      {activeSession ? (
        <div
          id="calls-filter"
          className="mt-3 flex flex-wrap items-center gap-2 rounded-sm border border-line bg-surface-2 px-2.5 py-2"
        >
          <span className="font-mono text-3xs text-faint">{t('connectors.calls_filter_label')}</span>
          <span className="min-w-0" title={activeSession}><Code>{activeSession}</Code></span>
          <Button
            id="calls-clear-filter"
            size="sm"
            icon={<X size={12} />}
            onClick={onClearSession}
          >
            {t('connectors.calls_filter_clear')}
          </Button>
        </div>
      ) : null}
      {calls.length === 0 ? (
        <div className="mt-3">
          <EmptyState
            icon={<Server size={20} strokeWidth={1.4} />}
            title={activeSession
              ? t('connectors.calls_filtered_empty_title')
              : t('connectors.calls_empty_title')}
            hint={activeSession
              ? t('connectors.calls_filtered_empty_hint')
              : t('connectors.calls_empty_hint')}
          />
        </div>
      ) : (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full border-collapse font-mono text-3xs">
            <thead>
              <tr className="text-faint">
                {columns.map((column) => (
                  <th key={column} className="border-b border-line px-2 py-1.5 text-left font-normal">
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {calls.map((call) => (
                <tr key={call.event_id ?? `${call.sequence}-${call.tool}`} className="text-ink-2">
                  <td className="border-b border-line/60 px-2 py-1.5">
                    {call.at ? new Date(call.at).toLocaleString() : '—'}
                  </td>
                  <td className="border-b border-line/60 px-2 py-1.5">{call.tool}</td>
                  <td className="border-b border-line/60 px-2 py-1.5">{call.verdict}</td>
                  <td className="border-b border-line/60 px-2 py-1.5">
                    {call.task_id ? (
                      <button
                        type="button"
                        data-task-id={call.task_id}
                        title={t('connectors.calls_task_open')}
                        onClick={() => onSelectTask(call.task_id)}
                        className="cursor-pointer text-left text-accent hover:underline focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-2 focus-visible:outline-accent"
                      >
                        {call.task_id}
                      </button>
                    ) : '—'}
                  </td>
                  <td className="border-b border-line/60 px-2 py-1.5">{call.evidence_count}</td>
                  <td className="border-b border-line/60 px-2 py-1.5">
                    <div className="flex flex-col gap-0.5">
                      <span>{clientText(t, call.client_name, call.client_version)}</span>
                      {call.session_id ? (
                        <span className="text-faint" title={call.session_id}>
                          {call.session_id.slice(0, 12)}…
                        </span>
                      ) : null}
                    </div>
                  </td>
                  <td className="border-b border-line/60 px-2 py-1.5">
                    {call.call_source && call.call_source !== 'unattributed'
                      ? call.call_source
                      : t('connectors.calls_unattributed')}
                  </td>
                  <td className="border-b border-line/60 px-2 py-1.5">{call.transport}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}

function TaskDetailPanel({
  taskId,
  onClose,
}: {
  taskId: string
  onClose: () => void
}) {
  const { t } = useTranslation()
  const detail = useAsync(() => api.task(taskId), [taskId])
  const evidenceColumns = [
    t('connectors.evidence_col_id'),
    t('connectors.evidence_col_type'),
    t('connectors.evidence_col_sha256'),
    t('connectors.evidence_col_integrity'),
  ]

  return (
    <Panel
      id="task-detail"
      title={(
        <span className="flex items-center gap-2">
          <FileCode2 size={13} className="text-accent" />
          {t('connectors.task_detail_title')}
        </span>
      )}
      meta={taskId}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="max-w-[68ch] text-[11.5px] leading-relaxed text-faint">
          {t('connectors.task_detail_note')}
        </p>
        <Button
          id="task-detail-close"
          size="sm"
          icon={<X size={12} />}
          onClick={onClose}
        >
          {t('connectors.task_detail_close')}
        </Button>
      </div>
      {detail.error ? (
        <ErrorState error={detail.error} onRetry={detail.refresh} />
      ) : detail.loading && !detail.data ? (
        <div className="p-4 font-mono text-3xs text-faint">{t('connectors.loading')}</div>
      ) : detail.data ? (
        <div className="mt-3 space-y-4">
          <FieldGrid>
            <Field label={t('connectors.task_detail_state')}>
              <span className="font-mono text-[11px] text-ink-2">{detail.data.state}</span>
            </Field>
            <Field label={t('connectors.task_detail_verdict')}>
              <span className="font-mono text-[11px] text-ink-2">
                {detail.data.verdict ?? t('connectors.task_detail_no_verdict')}
              </span>
            </Field>
          </FieldGrid>
          {detail.data.evidence_files.length === 0 ? (
            <EmptyState
              compact
              icon={<FileCode2 size={18} strokeWidth={1.4} />}
              title={t('connectors.task_detail_no_evidence')}
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse font-mono text-3xs">
                <thead>
                  <tr className="text-faint">
                    {evidenceColumns.map((column) => (
                      <th key={column} className="border-b border-line px-2 py-1.5 text-left font-normal">
                        {column}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {detail.data.evidence_files.map((file) => (
                    <tr key={file.evidence_id} className="text-ink-2">
                      <td className="border-b border-line/60 px-2 py-1.5">{file.evidence_id}</td>
                      <td className="border-b border-line/60 px-2 py-1.5">{file.type}</td>
                      <td className="border-b border-line/60 px-2 py-1.5 break-all">{file.sha256}</td>
                      <td className={`border-b border-line/60 px-2 py-1.5 ${
                        file.integrity === 'ok' ? 'text-pass' : 'text-fail'
                      }`}>
                        {file.integrity}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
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
  const sessions = useAsync(() => api.mcpSessions(), [])
  const [selectedSession, setSelectedSession] = useState('')
  const [selectedTask, setSelectedTask] = useState('')
  const calls = useAsync(
    () => api.mcpCalls(50, selectedSession || undefined),
    [selectedSession],
  )
  const refreshMcp = () => {
    sessions.refresh()
    calls.refresh()
  }
  const [transport, setTransport] = useState('stdio')
  const [verify, setVerify] = useState<ConnectorVerify | null>(null)
  const [checking, setChecking] = useState(false)
  const [verifyError, setVerifyError] = useState('')

  const runVerify = async () => {
    setChecking(true)
    setVerifyError('')
    try {
      setVerify(await api.connectorVerify({ transport }))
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
              transport={transport}
              onTransportChange={setTransport}
              onVerify={runVerify}
            />
          ))}
        </div>
      )}

      {sessions.error ? (
        <Panel><ErrorState error={sessions.error} onRetry={refreshMcp} /></Panel>
      ) : sessions.loading && !sessions.data ? (
        <Panel><div className="p-4 font-mono text-3xs text-faint">{t('connectors.loading')}</div></Panel>
      ) : (
        <McpSessionsPanel
          state={sessions.data}
          refreshing={sessions.refreshing}
          onRefresh={refreshMcp}
          activeSession={selectedSession}
          onViewCalls={setSelectedSession}
        />
      )}

      {calls.error ? (
        <Panel><ErrorState error={calls.error} onRetry={refreshMcp} /></Panel>
      ) : calls.loading && !calls.data ? (
        <Panel><div className="p-4 font-mono text-3xs text-faint">{t('connectors.loading')}</div></Panel>
      ) : (
        <McpCallsPanel
          state={calls.data}
          refreshing={calls.refreshing}
          onRefresh={refreshMcp}
          activeSession={selectedSession}
          onClearSession={() => setSelectedSession('')}
          onSelectTask={setSelectedTask}
        />
      )}

      {selectedTask ? (
        <TaskDetailPanel
          key={selectedTask}
          taskId={selectedTask}
          onClose={() => setSelectedTask('')}
        />
      ) : null}

      {verifyError ? <p className="font-mono text-3xs text-fail">{verifyError}</p> : null}
    </div>
  )
}
