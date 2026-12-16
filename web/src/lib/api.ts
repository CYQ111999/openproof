/**
 * One place that talks to the server.
 *
 * Every screen goes through `api`; no component calls `fetch` directly. That
 * keeps the base path, the error shape and the query serialisation in a single
 * file, which is what makes it cheap to add the streaming endpoints later.
 */

import type {
  AgentsResponse,
  Catalogue,
  CheckIndex,
  CollabSessionResponse,
  CollabSessionsResponse,
  ConnectorInvite,
  ConnectorVerify,
  ConnectorsResponse,
  McpCallsResponse,
  McpDiscovery,
  McpSessionsResponse,
  Constellation,
  DirectionChangeResponse,
  GovernanceTimeline,
  EvidenceIndex,
  EvidencePreview,
  Health,
  Overview,
  PlanResponse,
  PlanRunResponse,
  TaskDetail,
  TaskListResponse,
  TaskControl,
  TaskLog,
  TaskEvent,
  WorkflowResponse,
  WorkflowRun,
  WorkflowRunsResponse,
  WorkflowsResponse,
} from './types'

const BASE = '/api'

export class ApiError extends Error {
  status: number
  code: string
  /** Structured explanation, e.g. per-node validation problems. */
  detail?: unknown

  constructor(status: number, code: string, message: string, detail?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.detail = detail
  }
}

interface ErrorBody {
  error?: { code?: string; message?: string; detail?: unknown }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { Accept: 'application/json', ...(init?.headers ?? {}) },
    })
  } catch (cause) {
    // A failed fetch means the local server is not running. Say that, rather
    // than "network error" -- the fix is `openproof serve`.
    throw new ApiError(0, 'offline', cause instanceof Error ? cause.message : 'server unreachable')
  }

  if (!response.ok) {
    let code = 'http_error'
    let message = `${response.status} ${response.statusText}`
    let detail: unknown
    try {
      const body = (await response.json()) as ErrorBody
      if (body.error?.code) code = body.error.code
      if (body.error?.message) message = body.error.message
      detail = body.error?.detail
    } catch {
      /* non-JSON error body: keep the status line */
    }
    throw new ApiError(response.status, code, message, detail)
  }

  return (await response.json()) as T
}

/**
 * A write. Sent as JSON because the server requires that content type -- an HTML
 * form cannot produce it, which is half of the CSRF defence.
 */
function mutate<T>(path: string, method: 'POST' | 'PUT' | 'DELETE',
                   body?: unknown): Promise<T> {
  return request<T>(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body ?? {}),
  })
}

/**
 * Same-origin, local-only data file. Used by the trend page: the Python CLI
 * exports a JSON document to the local bundle directory and the page loads it
 * through a relative path. Scheme URLs, protocol-relative URLs and parent
 * traversal are rejected, so this can never be pointed at an external service.
 */
export function localDataPath(raw: string | null | undefined): string | null {
  if (!raw) return null
  const value = raw.trim()
  if (!value.startsWith('/') || value.startsWith('//')) return null
  if (/^[a-z][a-z0-9+.-]*:/i.test(value) || value.includes('\\')) return null
  if (value.split('/').some((part) => part === '..')) return null
  return value
}

async function localJson(path: string): Promise<unknown> {
  let response: Response
  try {
    response = await fetch(path, { headers: { Accept: 'application/json' } })
  } catch (cause) {
    throw new ApiError(0, 'local_file_unreadable',
      cause instanceof Error ? cause.message : 'local file unreadable')
  }
  if (!response.ok) {
    throw new ApiError(response.status, 'local_file_error',
      `${response.status} ${response.statusText}`)
  }
  try {
    return await response.json()
  } catch {
    throw new ApiError(response.status, 'local_file_invalid', 'not valid JSON')
  }
}

function query(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') search.set(key, String(value))
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

export interface TaskQuery {
  q?: string
  state?: string
  verdict?: string
  limit?: number
}

export const api = {
  localJson,
  health: () => request<Health>('/health'),
  overview: () => request<Overview>('/overview'),
  tasks: (params: TaskQuery = {}) => request<TaskListResponse>(`/tasks${query({ ...params })}`),
  task: (id: string) => request<TaskDetail>(`/tasks/${encodeURIComponent(id)}`),
  taskEvents: (id: string) =>
    request<{ task_id: string; events: TaskEvent[] }>(`/tasks/${encodeURIComponent(id)}/events`),
  taskControl: (id: string) =>
    request<TaskControl>(`/tasks/${encodeURIComponent(id)}/control`),
  taskLog: (id: string) =>
    request<TaskLog>(`/tasks/${encodeURIComponent(id)}/log`),
  cancelTask: (id: string, reason = 'user request') =>
    mutate<TaskControl>(`/tasks/${encodeURIComponent(id)}/cancel`, 'POST', { reason }),
  agents: () => request<AgentsResponse>('/agents'),
  evidence: () => request<EvidenceIndex>('/evidence'),
  evidencePreview: (id: string) =>
    request<EvidencePreview>(`/evidence/${encodeURIComponent(id)}`),
  checks: () => request<CheckIndex>('/checks'),
  constellation: () => request<Constellation>('/constellation'),
  workflows: () => request<WorkflowsResponse>('/workflows'),
  catalogue: () => request<Catalogue>('/catalogue'),
  workflow: (id: string) =>
    request<WorkflowResponse>(`/workflows/${encodeURIComponent(id)}`),
  workflowRuns: (id: string) =>
    request<WorkflowRunsResponse>(`/workflows/${encodeURIComponent(id)}/runs`),
  createWorkflow: (body: unknown) => mutate<WorkflowResponse>('/workflows', 'POST', body),
  updateWorkflow: (id: string, body: unknown) =>
    mutate<WorkflowResponse>(`/workflows/${encodeURIComponent(id)}`, 'PUT', body),
  deleteWorkflow: (id: string) =>
    mutate<null>(`/workflows/${encodeURIComponent(id)}`, 'DELETE'),
  runWorkflow: (id: string) =>
    mutate<{ run_id: string; workflow_id: string; accepted: boolean }>(
      `/workflows/${encodeURIComponent(id)}/run`, 'POST', {}),
  run: (runId: string) => request<WorkflowRun>(`/runs/${encodeURIComponent(runId)}`),
  /** Rendered by the Python report renderer, shown inside an iframe. */
  reportUrl: (id: string, verify = true) =>
    `${BASE}/tasks/${encodeURIComponent(id)}/report${verify ? '' : '?verify=0'}`,
  /** Batch 2: generate a checkable plan from a natural-language goal. */
  createPlan: (text: string, subject?: string) =>
    mutate<PlanResponse>('/plans', 'POST', { text, subject }),
  /** Confirm and hand the plan to the real workflow engine. */
  runFromPlan: (plan: unknown, confirm: boolean) =>
    mutate<PlanRunResponse>('/tasks/from-plan', 'POST', { plan, confirm }),
  /** Batch 4: real mainline direction timeline and change operations. */
  governanceTimeline: (goal?: string) =>
    request<GovernanceTimeline>(`/governance/timeline${goal ? `?goal=${encodeURIComponent(goal)}` : ''}`),
  governanceNode: (id: string) =>
    request<{ node: GovernanceTimeline['nodes'][number]; demo: false }>(
      `/governance/node/${encodeURIComponent(id)}`),
  directionChange: (body: unknown) =>
    mutate<DirectionChangeResponse>('/governance/direction-change', 'POST', body),
  /** Real multi-agent collaboration: serial relay + independent review. */
  collabSessions: () => request<CollabSessionsResponse>('/collab/sessions'),
  collabSession: (id: string) =>
    request<CollabSessionResponse>(`/collab/session/${encodeURIComponent(id)}`),
  createCollabSession: (body: unknown) =>
    mutate<CollabSessionResponse>('/collab/sessions', 'POST', body),
  cancelCollabSession: (id: string, reason = 'user request') =>
    mutate<CollabSessionResponse>(
      `/collab/session/${encodeURIComponent(id)}/cancel`, 'POST', { reason }),
  /** Connector centre: declarative MCP invite packages and real handshake. */
  connectors: () => request<ConnectorsResponse>('/connectors'),
  mcpDiscovery: () => request<McpDiscovery>('/mcp'),
  connectorInvite: (body: unknown) =>
    mutate<ConnectorInvite>('/connectors/invite', 'POST', body),
  connectorVerify: (body: unknown = {}) =>
    mutate<ConnectorVerify>('/connectors/verify', 'POST', body),
  mcpCalls: (limit = 50, sessionId?: string) =>
    request<McpCallsResponse>(`/connector/calls${query({ limit, session_id: sessionId })}`),
  mcpSessions: (limit = 50) =>
    request<McpSessionsResponse>(`/connector/sessions?limit=${limit}`),
}
