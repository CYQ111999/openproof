/**
 * The wire contract.
 *
 * These types mirror `openproof/runtime/webapi.py` field for field. Nothing is
 * invented here: if a field does not exist on the server, it does not exist in
 * the UI, and a screen that needs it shows a "not implemented" state instead of
 * a plausible-looking placeholder.
 */

export type ExecState = 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled'
export type Verdict = 'PASS' | 'WARNING' | 'FAIL' | 'SKIPPED' | 'ERROR'
export type IntegrityState = 'ok' | 'broken' | 'none' | 'unchecked'
export type AgentAvailability = 'available' | 'degraded'

export interface EvidenceSummary {
  total: number
  verified: number
  broken: number
  state: IntegrityState
  ids: string[]
}

export interface Health {
  ok: boolean
  version: string
  home: string
  started_at: string
  python: string
}

export interface TaskSummary {
  task_id: string
  module_id: string
  module_version: string
  capability: string
  state: ExecState
  verdict: Verdict | null
  verdict_code: number | null
  created_at: string
  subject_kind: string
  subject_label: string
  parent_task_id: string | null
  counts: Record<string, number>
  workspace: string
  duration_ms: number | null
  timed_out: boolean | null
  error: string | null
  evidence: EvidenceSummary
  has_report: boolean
  corrupt?: boolean
}

export interface CheckRow {
  key: string
  title: string
  status: Verdict
  count: number
  summary: string
  items: CheckItem[]
}

export interface CheckItem {
  message: string
  file: string | null
  line: number | null
  severity: string
}

export interface TaskEvent {
  seq: number | null
  type: string
  level: string
  at: string
  summary: string
}

export interface EvidenceFile {
  evidence_id: string
  type: string
  path: string
  sha256: string
  size_bytes: number
  redacted: boolean
  created_at: string
  integrity: 'ok' | 'broken'
}

/** Backend-owned execution control state; the UI never writes task state. */
export interface TaskControl {
  task_id: string
  state: string
  cancel_requested: boolean
  requested_at: string | null
  terminal: boolean
  cancel_supported: boolean
  transport: string
}

export interface TaskLog {
  task_id: string
  log: string
  truncated: boolean
}

export interface TaskDetail extends TaskSummary {
  /** Task-relative paths this node was handed by its upstream. */
  inputs: Record<string, string>
  rows: CheckRow[]
  notes: string[]
  metrics: Record<string, unknown>
  transport: string | null
  evidence_files: EvidenceFile[]
  events: TaskEvent[]
}

export interface TaskListResponse {
  generated_at: string
  items: TaskSummary[]
  total_before_limit: number
  demo: false
}

export interface Capability {
  name: string
  transport: string
  timeout_s: number
  inputs: string[]
  outputs: string[]
  network_hosts: string[]
  writes_workspace: boolean
  argument_names?: string[]
  http_method?: string
  mcp_tools?: string[]
}

export interface Agent {
  id: string
  name: string
  version: string
  kind: string
  trust: string
  capabilities: Capability[]
  healthy: boolean
  problems: string[]
  license: Record<string, string>
  origin: 'builtin' | 'external'
  availability: AgentAvailability
  tasks: {
    total: number
    succeeded: number
    failed: number
    last_run: string | null
  }
}

export interface AgentsResponse {
  generated_at: string
  agents: Agent[]
  totals: { total: number; builtin: number; external: number; degraded: number }
  demo: false
}

export interface ActivityEvent {
  seq: number | null
  type: string
  level: string
  at: string
  task_id: string
  module_id: string
  summary: string
}

export interface Overview {
  generated_at: string
  version: string
  tasks: {
    total: number
    states: Record<ExecState, number>
    verdicts: Record<Verdict, number>
    no_verdict: number
  }
  evidence: {
    files: number
    broken: number
    tasks: Record<IntegrityState, number>
  }
  agents: { total: number; builtin: number; external: number; degraded: number }
  recent_tasks: TaskSummary[]
  activity: ActivityEvent[]
  demo: false
}

export interface EvidenceIndex {
  generated_at: string
  items: Array<EvidenceFile & { task_id: string; module_id: string; task_state: ExecState }>
  totals: { total: number; verified: number; broken: number; bytes: number }
  demo: false
}

export interface EvidencePreview {
  evidence_id: string
  task_id: string
  path: string
  type: string
  bytes: number
  truncated: boolean
  binary: boolean
  content: string
}

export interface CheckIndex {
  generated_at: string
  checks: Array<{
    task_id: string
    module_id: string
    created_at: string
    key: string
    title: string
    status: Verdict
    count: number
    summary: string
    task_verdict: Verdict | null
    task_state: ExecState
  }>
  totals: Record<string, number> & { total: number }
  demo: false
}

export interface GraphNode {
  id: string
  kind: 'agent' | 'task'
  label: string
  sublabel: string
  status: string
  weight: number
  detail: Record<string, unknown>
  orbit: number
}

export interface GraphEdge {
  id: string
  source: string
  target: string
  kind: string
}

export interface Constellation {
  generated_at: string
  nodes: GraphNode[]
  edges: GraphEdge[]
  demo: false
}

export interface ModuleInfo {
  module_id: string
  name: string
  version: string
  kind: string
  trust: string
  healthy: boolean
  problems: string[]
  capabilities: Capability[]
}

export interface Catalogue {
  generated_at: string
  modules: ModuleInfo[]
  limits: {
    max_nodes: number
    max_edges: number
    max_literal_bytes: number
    max_concurrent_runs: number
    max_workflow_seconds: number
  }
  demo: false
}

/** One node input: an upstream node's output file, or literal text. */
export type NodeInput =
  | { node: string; output: string }
  | { literal: string }

export interface WorkflowNodeDef {
  id: string
  module_id: string
  capability: string
  label: string
  x: number
  y: number
  inputs: Record<string, NodeInput>
}

export interface WorkflowEdgeDef {
  id: string
  source: string
  target: string
}

export interface WorkflowDef {
  schema: string
  workflow_id: string
  name: string
  description: string
  subject: string
  revision: number
  created_at: string
  updated_at: string
  last_run_at: string
  nodes: WorkflowNodeDef[]
  edges: WorkflowEdgeDef[]
}

export interface RunBrief {
  run_id: string
  state: string
  verdict: string | null
  verdict_code: number | null
  started_at: string
  finished_at: string
  revision: number | null
  counts: Record<string, number>
  nodes_total: number
  nodes_failed: number
  nodes_skipped: number
}

export interface WorkflowSummary {
  workflow_id: string
  name: string
  description: string
  subject_label: string
  revision: number
  node_count: number
  edge_count: number
  updated_at: string
  last_run_at: string
  runs_total: number
  last_run: RunBrief | null
  running: boolean
  demo: false
}

export interface WorkflowsResponse {
  generated_at: string
  workflows: WorkflowSummary[]
  demo: false
}

export interface WorkflowResponse {
  workflow: WorkflowDef
  running: boolean
  runs: RunBrief[]
  demo: false
}

/** What a node consumed and concluded, read from its own task directory. */
export interface NodeRunDetail {
  task_id: string
  state: string
  verdict: string | null
  duration_ms: number | null
  error: string | null
  transport: string | null
  inputs: Record<string, string>
  rows: CheckRow[]
  metrics: Record<string, unknown>
  notes: string[]
  evidence: EvidenceFile[]
  integrity: TaskDetail['evidence']
  events: TaskEvent[]
  events_total: number
}

export interface RunNode {
  node_id: string
  label: string
  module_id: string
  capability: string
  state: 'queued' | 'running' | 'succeeded' | 'failed' | 'skipped'
  verdict: string | null
  task_id: string | null
  duration_ms: number
  rows: number
  items: number
  evidence: number
  error: string | null
  reason: string
  started_at: string
  finished_at: string
  detail: NodeRunDetail | null
}

export interface WorkflowRun {
  run_id: string
  workflow_id: string
  workflow_name: string
  revision: number | null
  state: string
  verdict: string | null
  verdict_code: number | null
  started_at: string
  finished_at: string
  order: string[]
  nodes: RunNode[]
  counts: Record<string, number>
  integrity: TaskDetail['evidence']
  events: TaskEvent[]
  running: boolean
  demo: false
}

export interface WorkflowRunsResponse {
  workflow_id: string
  runs: RunBrief[]
  demo: false
}

/* Batch 2: goal -> plan -> confirmed run */

export interface PlanStep {
  step_id: string
  tool: string
  path: string
  expected: string
  module_id: string
  capability: string
  risk_level: 'low' | 'medium' | 'high'
  needs_approval: boolean
  available: boolean
  reason: string
  inputs: Record<string, { node: string; output: string } | { literal: string }>
}

export interface Plan {
  plan_id: string
  goal_id: string
  goal: {
    goal_id: string
    original_text: string
    confirmed_constraints: string[]
    approved_at: string
    mainline_version: string
    deprecated_versions: string[]
  }
  subject: string
  steps: PlanStep[]
  snapshot: Record<string, unknown>
  direction_version: string
  risk_level: 'low' | 'medium' | 'high'
  needs_approval: boolean
  schema: string
}

export interface PlanResponse {
  plan: Plan
  demo: false
}

export interface PlanRun {
  run_id: string
  goal_id: string
  direction_version: string
  state: string
  verdict: string | null
  verdict_code: number | null
  workflow_id: string
  direction: { state: string; reasons: string[]; basis: Record<string, number> }
  executed: Array<{ step_id: string; tool: string; task_id: string; verdict: string | null; evidence: number }>
  skipped: Array<{ step_id: string; tool: string; verdict: string; reason: string }>
  evidence_checked: Array<{ evidence_id: string; task_id: string; direction_check: string }>
  plan: Plan
}

export interface PlanRunResponse {
  run: PlanRun
  demo: false
}

/* Batch 4: mainline direction governance */

export type TimelineState =
  | 'normal'
  | 'suggested_branch'
  | 'unauthorized_deviation'
  | 'historical_rollback'

export interface GovernanceApproval {
  approval_id: string
  change_id: string
  actor: string
  decision: string
  kind: string
  decided_at: string
  target_version: string
  tools: string[]
  paths: string[]
}

export interface GovernanceNode {
  node_id: string
  goal_id: string
  version: string
  state: TimelineState
  proposer: string
  reason: string
  timestamp: string
  event_ids: string[]
  evidence_ids: string[]
  approval_ids: string[]
  approvals: GovernanceApproval[]
  direction_checks: string[]
  direction_check: string
  verdict: string | null
  basis: Record<string, number>
  reasons: string[]
  source: string
}

export interface GovernanceTimeline {
  schema: string
  goal_id: string
  nodes: GovernanceNode[]
  counts: Record<string, number>
  generated_at: string
  demo: false
}

export interface DirectionChange {
  schema: string
  change_id: string
  goal_id: string
  from_version: string
  to_version: string
  reason: string
  proposed_by: 'user' | 'ai'
  state: string
  approvals: GovernanceApproval[]
  assessment: string | null
  impact: string[]
  evidence_ids: string[]
  created_at: string
}

export interface DirectionChangeResponse {
  change: DirectionChange
  demo: false
}

/* ---- Real multi-agent collaboration (serial relay + independent review) ---- */
export interface CollabRole {
  name: string
  duty: string
  capability: string
  inputs: string[]
  outputs: string[]
  available: boolean
  reason: string
}

export interface CollabRound {
  index: number
  role: string
  capability: string
  state: string
  verdict: string | null
  task_id: string
  run_id: string
  evidence_ids: string[]
  handoff_path: string
  reason: string
  self_claim: string
}

export interface CollabHandoff {
  from_role: string
  to_role: string
  evidence_ids: string[]
  memory_id: string
  path: string
  reason: string
}

export interface CollabConflictClaim {
  role: string
  verdict: string | null
  evidence_ids: string[]
}

export interface CollabConflict {
  claims: CollabConflictClaim[]
  evidence_ids: string[]
}

export interface CollabSession {
  schema: string
  session_id: string
  goal: string
  state: string
  roles: CollabRole[]
  reviewer: string
  rounds: CollabRound[]
  handoffs: CollabHandoff[]
  conflicts: CollabConflict[]
  direction_check: string
  review_verdict: string | null
  plan_run_id: string
  workflow_id: string
  task_directory: string
  created_at: string
}

export interface CollabSessionsResponse {
  sessions: CollabSession[]
  demo: false
}

export interface CollabSessionResponse {
  session: CollabSession
  demo: false
}

/* ---- Connector centre v1 (MCP invite / outbound exposure) ---- */
export interface ConnectorInfo {
  connector_id: string
  name: string
  transports: string[]
  trust: string
  description: string
  homepage: string
}

export interface ConnectorsResponse {
  schema: string
  connectors: ConnectorInfo[]
  demo: false
}

export interface ConnectorInvite {
  schema: string
  connector_id: string
  name: string
  transport: string
  trust: string
  variant?: 'exact' | 'portable'
  portable?: boolean
  host: string
  port: number
  platform_url: string
  health_url: string
  mcp_config: Record<string, unknown>
  mcp_configs?: Record<string, unknown>
  placeholders?: string[]
  content: string
  demo: false
  output_path?: string
}

export interface ConnectorVerify {
  schema: string
  transport: string
  connected: boolean
  protocol_version: string | null
  tools: string[]
  health_ok: boolean | null
  reason: string
  demo: false
}

export interface McpCallRecord {
  event_id: string | null
  sequence: number | null
  at: string | null
  tool: string
  verdict: string
  task_id: string
  evidence_count: number
  transport: string
  call_source: string
  client_identity: string
  session_id: string
  client_name: string
  client_version: string
  is_error: boolean
}

export interface McpCallsResponse {
  schema: string
  calls: McpCallRecord[]
  total: number
  demo: false
}

export interface McpSessionRecord {
  event_id: string | null
  sequence: number | null
  session_id: string
  transport: string
  client_name: string
  client_version: string
  started_at: string
  call_count: number
}

export interface McpSessionsResponse {
  schema: string
  sessions: McpSessionRecord[]
  total: number
  demo: false
}

export interface McpToolDefinition {
  name: string
  description: string
  inputSchema: Record<string, unknown>
}

export interface McpDiscovery {
  schema: string
  name: string
  version: string
  transports: string[]
  tools: McpToolDefinition[]
  protocol_version: string
  demo: false
}

/* Local history trend contract. Mirrors openproof/history.py field for field;
   no UI-only field is added and nothing is fetched from an external service. */

export interface TrendTargetRef {
  id: string
  label: string
  fingerprint: string
}

export interface TrendGate {
  code: number
  label: string
  threshold: string | null
}

export interface TrendSource {
  kind: string | null
  file: string | null
}

export interface TrendTimelineItem {
  record_id: string
  recorded_at: string | null
  scan_time: string | null
  source: TrendSource
  target: TrendTargetRef
  status: string
  gate: TrendGate
  finding_count: number
  by_severity: Record<string, number>
  error_type: string | null
}

export interface TrendRule {
  rule_id: string
  tool: string
  category: string
  count: number
}

export interface TrendTargetSummary extends TrendTargetRef {
  scans: number
  finding_count: number
  first_recorded_at: string | null
  last_recorded_at: string | null
  first_finding_count: number
  last_finding_count: number
  delta: number
  last_gate_code: number
  last_gate_label: string
}

export interface TrendsDocument {
  schema: string
  source_count: number
  skipped_records: number
  severity_distribution: Record<string, number>
  rules_top: TrendRule[]
  targets: TrendTargetSummary[]
  timeline: TrendTimelineItem[]
  notes: string[]
}
