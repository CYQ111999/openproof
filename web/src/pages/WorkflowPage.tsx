import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Background,
  BackgroundVariant,
  Handle,
  Position,
  ReactFlow,
  ReactFlowProvider,
  addEdge,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Connection,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import '@/styles/graph.css'
import {
  Crosshair,
  Minus,
  Play,
  Plus,
  Save,
  Trash2,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { ErrorState, LoadingLine } from '@/components/ui/feedback'
import { PageHeader, Panel } from '@/components/ui/panel'
import { Button, Input, Select } from '@/components/ui/primitives'
import { ToneDot, VerdictChip } from '@/components/ui/status'
import { api, ApiError } from '@/lib/api'
import { cn } from '@/lib/cn'
import { formatDuration, formatRelativeShort } from '@/lib/format'
import { eventStream } from '@/lib/events'
import { useAsync, useLiveEvents } from '@/lib/hooks'
import { TONE_CLASS, type Tone } from '@/lib/tone'
import type {
  Capability,
  ModuleInfo,
  NodeInput,
  TaskEvent,
  WorkflowDef,
  WorkflowRun,
} from '@/lib/types'

/* ---------------------------------------------------------------------------
   Workflow editor -- definitions and real execution

   A node is one registered capability, chosen from the catalogue the server
   reports; the canvas never invents a module id. Saving writes a versioned
   definition; running hands it to the engine, which uses the same runner a CLI
   run uses, so every node gets its own task, events and evidence.

   Node colour is *execution state from the server*. When nothing has run, no
   node claims to be running.
--------------------------------------------------------------------------- */

type NodeState = 'queued' | 'running' | 'succeeded' | 'failed' | 'skipped'

const STATE_TONE: Record<NodeState, Tone> = {
  queued: 'neutral',
  running: 'accent',
  succeeded: 'pass',
  failed: 'fail',
  skipped: 'skip',
}

type WFData = {
  label: string
  module_id: string
  capability: string
  inputs: Record<string, NodeInput>
  /** Filled from the run record; absent means "nothing known". */
  runState?: NodeState
  runVerdict?: string | null
  [key: string]: unknown
}

function WorkflowNodeView({ data, selected }: NodeProps<Node<WFData>>) {
  const { t } = useTranslation()
  const tone = data.runState ? STATE_TONE[data.runState] : null
  return (
    <div
      className={cn(
        'op-node op-node--workflow',
        selected && 'border-accent/70',
        tone && `op-node--${tone}`,
      )}
    >
      <Handle type="target" position={Position.Left} />
      <span className="flex items-center gap-1.5">
        {tone ? (
          <ToneDot tone={tone} />
        ) : (
          <span className="h-[6px] w-[6px] shrink-0 rounded-[1px] border border-line-hard" />
        )}
        <span className="font-mono text-[9px] uppercase tracking-[0.1em] text-faint">
          {data.runState ? t(`workflow.node_state.${data.runState}`) : data.capability}
        </span>
        {data.runVerdict ? (
          <span className={cn('font-mono text-[9px]', TONE_CLASS[verdictTone(data.runVerdict)].text)}>
            {data.runVerdict}
          </span>
        ) : null}
      </span>
      <span className="op-node__title">{data.label}</span>
      <span className="op-node__sub truncate">
        {data.module_id} · {data.capability}
      </span>
      <Handle type="source" position={Position.Right} />
    </div>
  )
}

function verdictTone(verdict: string): Tone {
  const key = verdict.toUpperCase()
  if (key === 'PASS') return 'pass'
  if (key === 'WARNING') return 'warn'
  if (key === 'FAIL') return 'fail'
  if (key === 'ERROR') return 'error'
  return 'skip'
}

const NODE_TYPES = { workflowNode: WorkflowNodeView }

interface Draft {
  workflow_id: string | null
  name: string
  description: string
  subject: string
  revision: number
  running: boolean
}

function draftFrom(spec: WorkflowDef | null): Draft {
  if (!spec) {
    return {
      workflow_id: null,
      name: '',
      description: '',
      subject: '',
      revision: 0,
      running: false,
    }
  }
  return {
    workflow_id: spec.workflow_id,
    name: spec.name,
    description: spec.description,
    subject: spec.subject,
    revision: spec.revision,
    running: false,
  }
}

function toFlow(spec: WorkflowDef): { nodes: Node<WFData>[]; edges: Edge[] } {
  return {
    nodes: spec.nodes.map((node) => ({
      id: node.id,
      type: 'workflowNode',
      position: { x: node.x, y: node.y },
      data: {
        label: node.label || node.id,
        module_id: node.module_id,
        capability: node.capability,
        inputs: { ...node.inputs },
      },
    })),
    edges: spec.edges.map((edge) => ({
      id: edge.id,
      source: edge.source,
      target: edge.target,
      type: 'smoothstep',
      style: { stroke: 'rgba(150,172,200,.28)', strokeWidth: 1 },
    })),
  }
}

const EDGE_STYLE = { stroke: 'rgba(150,172,200,.28)', strokeWidth: 1 }
const EDGE_ACTIVE = { stroke: 'rgba(78,224,200,.55)', strokeWidth: 1.4 }

/* Node positions are a *view* concern: they never enter the workflow payload
   (which only carries module/capability/inputs/edges). They are persisted in
   localStorage per workflow id so a drag survives reload without rewriting the
   stored execution definition. */
const LAYOUT_STORAGE_KEY = 'openproof.workflow.layout.v1'
type LayoutMap = Record<string, Record<string, { x: number; y: number }>>

function readLayout(): LayoutMap {
  try {
    const raw = window.localStorage.getItem(LAYOUT_STORAGE_KEY)
    if (!raw) return {}
    const parsed: unknown = JSON.parse(raw)
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed)
      ? (parsed as LayoutMap)
      : {}
  } catch {
    return {}
  }
}

function writeLayout(map: LayoutMap): void {
  try {
    window.localStorage.setItem(LAYOUT_STORAGE_KEY, JSON.stringify(map))
  } catch {
    /* private mode / quota: layout is a non-essential view state */
  }
}

function withSavedPositions(workflowId: string, nodes: Node<WFData>[]): Node<WFData>[] {
  const saved = readLayout()[workflowId]
  if (!saved) return nodes
  return nodes.map((node) => {
    const pos = saved[node.id]
    if (!pos || typeof pos.x !== 'number' || typeof pos.y !== 'number') return node
    return { ...node, position: { x: pos.x, y: pos.y } }
  })
}

function persistPositions(workflowId: string, nodes: Node<WFData>[]): void {
  const map = readLayout()
  const positions: Record<string, { x: number; y: number }> = {}
  for (const node of nodes) {
    positions[node.id] = { x: Math.round(node.position.x), y: Math.round(node.position.y) }
  }
  map[workflowId] = positions
  writeLayout(map)
}

export function WorkflowPage() {
  const { t } = useTranslation()
  const list = useAsync(() => api.workflows(), [])
  const catalogue = useAsync(() => api.catalogue(), [])

  const [draft, setDraft] = useState<Draft>(draftFrom(null))
  const [nodes, setNodes, rawOnNodesChange] = useNodesState<Node<WFData>>([])
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [dirty, setDirty] = useState(false)
  const [busy, setBusy] = useState<null | 'new' | 'save' | 'run' | 'delete' | 'load'>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [problems, setProblems] = useState<Array<{ node?: string; message: string }>>([])
  const [runId, setRunId] = useState<string | null>(null)
  const [run, setRun] = useState<WorkflowRun | null>(null)

  const modules = catalogue.data?.modules ?? []
  const limits = catalogue.data?.limits

  /* ---- load one definition ------------------------------------------- */
  const loadSpec = useCallback(async (workflowId: string) => {
    setBusy('load')
    setProblem(null)
    setProblems([])
    try {
      const response = await api.workflow(workflowId)
      const flow = toFlow(response.workflow)
      setDraft({ ...draftFrom(response.workflow), running: response.running })
      // Layout is a local view state; the stored definition keeps its own x/y.
      // Seed the view store on load so a fresh browser has a complete baseline.
      const positioned = withSavedPositions(response.workflow.workflow_id, flow.nodes)
      setNodes(positioned)
      persistPositions(response.workflow.workflow_id, positioned)
      setEdges(flow.edges)
      setSelectedId(null)
      setDirty(false)
      setRun(null)
      setRunId(response.runs[0]?.run_id ?? null)
    } catch (error) {
      setProblem(describe(error))
    } finally {
      setBusy(null)
    }
  }, [setEdges, setNodes])

  // First paint only: open the most recently updated workflow, so the page shows
  // real content instead of an empty canvas. A plain `activeId` guard would
  // re-open it the moment the user asked for a *new* (empty) workflow.
  const bootstrapped = useRef(false)
  useEffect(() => {
    if (bootstrapped.current || !list.data) return
    bootstrapped.current = true
    const first = list.data.workflows[0]
    if (first) void loadSpec(first.workflow_id)
  }, [list.data, loadSpec])

  /* ---- live run state -------------------------------------------------- */
  const refreshRun = useCallback(async () => {
    if (!runId) return
    try {
      const data = await api.run(runId)
      setRun(data)
      if (!data.running) list.refresh()
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) setRun(null)
      else setProblem(describe(error))
    }
  }, [runId, list])

  useEffect(() => {
    if (!runId) return
    void refreshRun()
    // Safety net only: the shared SSE stream drives normal updates. A slow
    // poll remains while the stream is reconnecting or in fallback mode.
    const timer = window.setInterval(() => {
      if (eventStream.getStatus() !== 'live') void refreshRun()
    }, 5000)
    return () => window.clearInterval(timer)
  }, [runId, refreshRun])

  useLiveEvents((event) => {
    if (!runId || !event.workflow_id) return
    if (event.workflow_id !== draft.workflow_id) return
    void refreshRun()
  }, {}, [runId, draft.workflow_id, refreshRun])

  /* ---- node layout is local view state, never part of the definition --- */
  const layoutRef = useRef<{ id: string; nodes: Node<WFData>[] }>({ id: '', nodes: [] })
  layoutRef.current = { id: draft.workflow_id ?? '', nodes }

  const onNodesChange = useCallback(
    (changes: Parameters<typeof rawOnNodesChange>[0]) => {
      rawOnNodesChange(changes)
      // Persist only when a drag settles. Selection/dimension changes must not
      // churn storage; a position change with dragging=false is the end of a drag.
      const settled = changes.some(
        (change) => change.type === 'position' && change.dragging === false,
      )
      if (settled) {
        const { id, nodes: current } = layoutRef.current
        if (id) persistPositions(id, current)
      }
    },
    [rawOnNodesChange],
  )

  /* ---- canvas nodes with run state merged in -------------------------- */
  const runNodes = useMemo(() => {
    const map = new Map<string, { state: NodeState; verdict: string | null }>()
    for (const node of run?.nodes ?? []) map.set(node.node_id, { state: node.state, verdict: node.verdict })
    return map
  }, [run])

  const displayNodes = useMemo<Node<WFData>[]>(
    () =>
      nodes.map((node) => {
        const state = runNodes.get(node.id)
        return {
          ...node,
          data: {
            ...node.data,
            runState: state?.state,
            runVerdict: state?.verdict ?? null,
          },
        }
      }),
    [nodes, runNodes],
  )

  const displayEdges = useMemo<Edge[]>(
    () =>
      edges.map((edge) => {
        const source = runNodes.get(edge.source)
        const target = runNodes.get(edge.target)
        const active = source?.state === 'succeeded' && target?.state === 'running'
        return {
          ...edge,
          style: active ? EDGE_ACTIVE : EDGE_STYLE,
          animated: active,
        }
      }),
    [edges, runNodes],
  )

  /* ---- mutations ------------------------------------------------------ */
  const newWorkflow = () => {
    setDraft(draftFrom(null))
    setNodes([])
    setEdges([])
    setSelectedId(null)
    setDirty(false)
    setRun(null)
    setRunId(null)
    setProblem(null)
    setProblems([])
  }

  const addNode = (module: ModuleInfo, capability: Capability) => {
    const index = nodes.length + 1
    const id = nextNodeId(nodes.map((node) => node.id))
    const inputs: Record<string, NodeInput> = {}
    setNodes((current) => [
      ...current,
      {
        id,
        type: 'workflowNode',
        position: { x: 80 + ((index - 1) % 3) * 260, y: 80 + Math.floor((index - 1) / 3) * 150 },
        data: {
          label: `${capability.name} ${index}`,
          module_id: module.module_id,
          capability: capability.name,
          inputs,
        },
      },
    ])
    setSelectedId(id)
    setDirty(true)
  }

  const removeNode = (nodeId: string) => {
    setNodes((current) => current.filter((node) => node.id !== nodeId))
    setEdges((current) => current.filter((edge) => edge.source !== nodeId && edge.target !== nodeId))
    setSelectedId(null)
    setDirty(true)
  }

  const patchNode = (nodeId: string, patch: Partial<WFData>) => {
    setNodes((current) =>
      current.map((node) =>
        node.id === nodeId ? { ...node, data: { ...node.data, ...patch } } : node,
      ),
    )
    setDirty(true)
  }

  const onConnect = useCallback(
    (connection: Connection) => {
      if (!connection.source || !connection.target || connection.source === connection.target) return
      const edgeId = `e-${connection.source}-${connection.target}`.slice(0, 24)
      setEdges((current) =>
        current.some((edge) => edge.id === edgeId)
          ? current
          : addEdge({ ...connection, id: edgeId, type: 'smoothstep', style: EDGE_STYLE }, current),
      )
      // Wire the consumer's declared inputs to the producer's envelope. It is a
      // default the user can change, not a hidden rule: the inspector shows it.
      const target = nodes.find((node) => node.id === connection.target)
      if (target) {
        const spec = findCapability(modules, target.data.module_id, target.data.capability)
        const declared = spec?.inputs ?? []
        if (declared.length) {
          const next = { ...target.data.inputs }
          let changed = false
          for (const name of declared) {
            if (!next[name]) {
              next[name] = { node: connection.source, output: 'result.json' }
              changed = true
            }
          }
          if (changed) patchNode(target.id, { inputs: next })
        }
      }
      setDirty(true)
    },
    // patchNode closes over setNodes only; the rest are stable setters.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [modules, nodes, setEdges],
  )

  const payload = () => ({
    name: draft.name.trim(),
    description: draft.description.trim(),
    subject: draft.subject.trim(),
    nodes: nodes.map((node) => ({
      id: node.id,
      module_id: node.data.module_id,
      capability: node.data.capability,
      label: node.data.label,
      x: Math.round(node.position.x),
      y: Math.round(node.position.y),
      inputs: node.data.inputs,
    })),
    edges: edges.map((edge) => ({ id: edge.id, source: edge.source, target: edge.target })),
  })

  const save = async (): Promise<string | null> => {
    setBusy('save')
    setProblem(null)
    setProblems([])
    try {
      const response = draft.workflow_id
        ? await api.updateWorkflow(draft.workflow_id, payload())
        : await api.createWorkflow(payload())
      const saved = response.workflow
      setDraft((current) => ({
        ...current,
        workflow_id: saved.workflow_id,
        revision: saved.revision,
        name: saved.name,
      }))
      setDirty(false)
      list.refresh()
      return saved.workflow_id
    } catch (error) {
      applyError(error)
      return null
    } finally {
      setBusy(null)
    }
  }

  const runWorkflow = async () => {
    setProblem(null)
    setProblems([])
    let id = draft.workflow_id
    // Running an unsaved canvas would execute a different graph than the one on
    // screen, so save first and run the stored definition.
    if (dirty || !id) {
      id = await save()
      if (!id) return
    }
    setBusy('run')
    try {
      const response = await api.runWorkflow(id)
      setRunId(response.run_id)
      setRun(null)
      list.refresh()
    } catch (error) {
      applyError(error)
    } finally {
      setBusy(null)
    }
  }

  const removeWorkflow = async () => {
    if (!draft.workflow_id) return
    if (!window.confirm(t('workflow.delete_confirm'))) return
    setBusy('delete')
    try {
      await api.deleteWorkflow(draft.workflow_id)
      newWorkflow()
      list.refresh()
    } catch (error) {
      applyError(error)
    } finally {
      setBusy(null)
    }
  }

  function applyError(error: unknown) {
    const problemsFromServer = extractProblems(error)
    if (problemsFromServer.length) setProblems(problemsFromServer)
    setProblem(describe(error))
  }

  /* ---- render --------------------------------------------------------- */
  if (list.loading || catalogue.loading) return <LoadingLine />
  if (list.error) return <ErrorState error={list.error} onRetry={list.refresh} />
  if (catalogue.error) return <ErrorState error={catalogue.error} onRetry={catalogue.refresh} />

  const workflows = list.data?.workflows ?? []
  const selected = nodes.find((node) => node.id === selectedId) ?? null
  const runNode = run?.nodes.find((node) => node.node_id === selectedId) ?? null
  const running = Boolean(run?.running) || draft.running

  return (
    <div className="space-y-4">
      <PageHeader
        kicker={t('workflow.kicker')}
        title={t('workflow.title')}
        subtitle={t('workflow.subtitle')}
        actions={
          <>
            <Button size="sm" icon={<Plus size={12} />} onClick={newWorkflow} disabled={busy === 'save'}>
              {t('workflow.new')}
            </Button>
            <Button
              size="sm"
              icon={<Save size={12} />}
              onClick={() => void save()}
              disabled={busy === 'save' || nodes.length === 0}
              title={dirty ? t('workflow.unsaved') : t('workflow.saved')}
            >
              {busy === 'save' ? t('workflow.saving') : t('workflow.save')}
            </Button>
            <Button
              size="sm"
              variant="primary"
              icon={<Play size={12} />}
              onClick={() => void runWorkflow()}
              disabled={busy === 'run' || running || nodes.length === 0 || !draft.subject.trim()}
              title={running ? t('workflow.single_run') : undefined}
            >
              {running ? t('workflow.running') : t('workflow.run')}
            </Button>
          </>
        }
      />

      <div className="grid gap-4 xl:grid-cols-[240px_minmax(0,1fr)_300px]">
        {/* ---- definitions + catalogue ---------------------------------- */}
        <div className="space-y-4 self-start">
          <Panel>
            <div className="panel-head">
              <h2 className="label">{t('workflow.list')}</h2>
              <span className="font-mono text-3xs text-faint">{workflows.length}</span>
            </div>
            {workflows.length === 0 ? (
              <p className="px-3 py-4 text-[11px] leading-relaxed text-faint">{t('workflow.create_first')}</p>
            ) : (
              <ul className="p-1.5">
                {workflows.map((item) => (
                  <li key={item.workflow_id}>
                    <button
                      type="button"
                      onClick={() => void loadSpec(item.workflow_id)}
                      className={cn(
                        'flex w-full flex-col gap-1 rounded-sm border px-2.5 py-2 text-left transition-colors duration-120',
                        item.workflow_id === draft.workflow_id
                          ? 'border-[rgba(78,224,200,.4)] bg-accent-soft'
                          : 'border-transparent hover:border-line hover:bg-surface-2',
                      )}
                    >
                      <span className="flex items-center gap-1.5">
                        <span
                          className={cn(
                            'h-[6px] w-[6px] shrink-0 rounded-[1px]',
                            item.running ? 'bg-accent' : item.last_run
                              ? TONE_CLASS[stateTone(item.last_run)].dot
                              : 'border border-line-hard',
                          )}
                        />
                        <span className="min-w-0 flex-1 truncate text-[12px] text-ink">{item.name}</span>
                      </span>
                      <span className="flex items-center gap-1.5 pl-[14px] font-mono text-3xs text-faint">
                        <span>{item.node_count}n</span>
                        <span>·</span>
                        <span>{item.last_run ? item.last_run.verdict ?? item.last_run.state : t('workflow.never_run')}</span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel>
            <div className="panel-head">
              <h2 className="label">{t('workflow.add_node')}</h2>
            </div>
            <p className="px-3 pb-1 pt-2 text-[10px] leading-relaxed text-faint">{t('workflow.palette_hint')}</p>
            <ul className="p-1.5">
              {modules.flatMap((module) =>
                module.capabilities.map((capability) => (
                  <li key={`${module.module_id}:${capability.name}`}>
                    <button
                      type="button"
                      disabled={!module.healthy}
                      onClick={() => addNode(module, capability)}
                      title={module.problems[0] ?? `${module.module_id} v${module.version}`}
                      className="group flex w-full items-center gap-2 rounded-sm px-2 py-1.5 text-left transition-colors duration-120 hover:bg-surface-2 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-mono text-[11px] text-ink-2 group-hover:text-ink">
                          {capability.name}
                        </span>
                        <span className="block truncate font-mono text-3xs text-faint">{module.module_id}</span>
                      </span>
                      <Plus size={11} className="shrink-0 text-faint/60 group-hover:text-accent" aria-hidden />
                    </button>
                  </li>
                )),
              )}
            </ul>
            {limits ? (
              <p className="border-t border-line px-3 py-2 text-[10px] leading-relaxed text-faint">
                {t('workflow.limits', {
                  nodes: limits.max_nodes,
                  minutes: Math.round(limits.max_workflow_seconds / 60),
                })}
              </p>
            ) : null}
          </Panel>
        </div>

        {/* ---- canvas --------------------------------------------------- */}
        <div className="space-y-3">
          <div className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <label className="block">
              <span className="label mb-1 block">{t('workflow.name')}</span>
              <Input
                value={draft.name}
                placeholder={t('workflow.name_placeholder')}
                onChange={(event) => {
                  setDraft((current) => ({ ...current, name: event.target.value }))
                  setDirty(true)
                }}
              />
            </label>
            <label className="block">
              <span className="label mb-1 block">
                {t('workflow.subject')}
                {draft.revision ? (
                  <span className="ml-1.5 font-mono text-3xs normal-case text-faint">
                    {t('workflow.saved_revision', { rev: draft.revision })}
                  </span>
                ) : null}
              </span>
              <Input
                value={draft.subject}
                placeholder={t('workflow.subject_hint')}
                spellCheck={false}
                onChange={(event) => {
                  setDraft((current) => ({ ...current, subject: event.target.value }))
                  setDirty(true)
                }}
              />
            </label>
          </div>

          <div className="relative h-[min(58vh,560px)] min-h-[380px] overflow-hidden rounded-md border border-line bg-surface/40">
            <ReactFlowProvider>
              <Canvas
                nodes={displayNodes}
                edges={displayEdges}
                onNodesChange={onNodesChange}
                onEdgesChange={onEdgesChange}
                onConnect={onConnect}
                onSelect={setSelectedId}
              />
            </ReactFlowProvider>
            {nodes.length === 0 ? (
              <div
                data-testid="workflow-canvas-empty"
                className="pointer-events-none absolute inset-0 flex items-center justify-center px-6 text-center"
              >
                <p className="max-w-xs text-[11.5px] leading-relaxed text-faint">
                  {t('workflow.canvas_empty')}
                </p>
              </div>
            ) : null}
            <div className="pointer-events-none absolute bottom-3 left-3 font-mono text-3xs text-faint/70">
              {t('workflow.canvas_hint')}
            </div>
            <div className="pointer-events-none absolute bottom-3 right-3 font-mono text-3xs text-faint/50">
              {t('workflow.layout_local')}
            </div>
          </div>

          {problem ? (
            <div className="rounded-sm border border-[rgba(255,107,116,.32)] bg-[rgba(255,107,116,.06)] px-3.5 py-2.5">
              <p className="text-[11.5px] font-semibold text-fail">{t('workflow.invalid')}</p>
              <p className="mt-1 text-[11px] leading-relaxed text-ink-2">{problem}</p>
              {problems.length > 0 ? (
                <ul className="mt-1.5 space-y-0.5">
                  {problems.map((item, index) => (
                    <li key={`${item.node ?? 'x'}-${index}`} className="font-mono text-[10px] text-muted">
                      {item.node ? <span className="text-fail">{item.node}</span> : null}
                      {item.node ? ' · ' : null}
                      {item.message}
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : null}

          {run ? <RunStrip run={run} onSelect={setSelectedId} selectedId={selectedId} /> : null}
        </div>

        {/* ---- inspector ------------------------------------------------ */}
        <div className="space-y-4 self-start">
          <Panel>
            <div className="panel-head">
              <h2 className="label">{t('workflow.inspector')}</h2>
              {selected ? (
                <button
                  type="button"
                  onClick={() => removeNode(selected.id)}
                  title={t('workflow.delete_node')}
                  aria-label={t('workflow.delete_node')}
                  className="text-faint transition-colors duration-120 hover:text-fail"
                >
                  <Trash2 size={12} />
                </button>
              ) : null}
            </div>
            {selected ? (
              <NodeConfig
                node={selected}
                nodes={nodes}
                edges={edges}
                modules={modules}
                onChange={(patch) => patchNode(selected.id, patch)}
              />
            ) : (
              <p className="px-3 py-4 text-[11px] leading-relaxed text-faint">{t('workflow.select_node')}</p>
            )}
          </Panel>

          {selected && runNode ? <NodeResult node={runNode} /> : null}

          {draft.workflow_id ? (
            <button
              type="button"
              onClick={() => void removeWorkflow()}
              disabled={busy === 'delete' || running}
              className="flex w-full items-center justify-center gap-1.5 rounded-sm border border-line px-2 py-1.5 text-[11px] text-faint transition-colors duration-120 hover:border-[rgba(255,107,116,.4)] hover:text-fail disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Trash2 size={11} aria-hidden />
              {t('workflow.delete')}
            </button>
          ) : null}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3 font-mono text-3xs text-faint">
        <span className="flex items-center gap-2">
          {(['queued', 'running', 'succeeded', 'failed', 'skipped'] as NodeState[]).map((state) => (
            <span key={state} className="flex items-center gap-1">
              <ToneDot tone={STATE_TONE[state]} />
              {t(`workflow.node_state.${state}`)}
            </span>
          ))}
        </span>
        <span className="text-faint/70">graph by React Flow (MIT)</span>
      </div>
    </div>
  )
}

/* ---------------------------------------------------------------------------
   canvas
--------------------------------------------------------------------------- */

function Canvas({
  nodes,
  edges,
  onNodesChange,
  onEdgesChange,
  onConnect,
  onSelect,
}: {
  nodes: Node<WFData>[]
  edges: Edge[]
  onNodesChange: (changes: Parameters<typeof useNodesState>[0] extends never ? never : any) => void
  onEdgesChange: (changes: any) => void
  onConnect: (connection: Connection) => void
  onSelect: (id: string | null) => void
}) {
  const { t } = useTranslation()
  const { fitView, zoomIn, zoomOut } = useReactFlow()

  useEffect(() => {
    // Two passes: the first runs before React Flow has measured the node boxes
    // (they are still 0x0), the second after layout has settled. One pass leaves
    // the graph pinned to a corner.
    const early = window.setTimeout(() => fitView({ padding: 0.2, maxZoom: 1.15 }), 60)
    const settled = window.setTimeout(() => fitView({ padding: 0.2, maxZoom: 1.15 }), 320)
    return () => {
      window.clearTimeout(early)
      window.clearTimeout(settled)
    }
  }, [fitView, nodes.length])

  return (
    <>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={NODE_TYPES}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        onNodeClick={(_, node) => onSelect(node.id)}
        onPaneClick={() => onSelect(null)}
        fitView
        fitViewOptions={{ padding: 0.18, maxZoom: 1.1 }}
        minZoom={0.4}
        maxZoom={1.6}
        proOptions={{ hideAttribution: false }}
      >
        <Background variant={BackgroundVariant.Dots} gap={24} size={1} color="rgba(150,172,200,.18)" />
      </ReactFlow>
      <div className="absolute right-3 top-3 flex flex-col gap-1">
        <ZoomButton onClick={() => zoomIn()} label={t('workflow.zoom_in')}>
          <Plus size={13} />
        </ZoomButton>
        <ZoomButton onClick={() => zoomOut()} label={t('workflow.zoom_out')}>
          <Minus size={13} />
        </ZoomButton>
        <ZoomButton onClick={() => fitView({ padding: 0.18, maxZoom: 1.1 })} label={t('workflow.fit')}>
          <Crosshair size={13} />
        </ZoomButton>
      </div>
    </>
  )
}

function ZoomButton({
  onClick,
  label,
  children,
}: {
  onClick: () => void
  label: string
  children: React.ReactNode
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      title={label}
      aria-label={label}
      className="flex h-7 w-7 items-center justify-center rounded-sm border border-line bg-surface/92 text-muted backdrop-blur-sm transition-colors duration-120 hover:border-line-hard hover:text-ink"
    >
      {children}
    </button>
  )
}

/* ---------------------------------------------------------------------------
   node inspector
--------------------------------------------------------------------------- */

function NodeConfig({
  node,
  nodes,
  edges,
  modules,
  onChange,
}: {
  node: Node<WFData>
  nodes: Node<WFData>[]
  edges: Edge[]
  modules: ModuleInfo[]
  onChange: (patch: Partial<WFData>) => void
}) {
  const { t } = useTranslation()
  const module = modules.find((item) => item.module_id === node.data.module_id)
  const capability = module?.capabilities.find((item) => item.name === node.data.capability)
  const declared = capability?.inputs ?? []
  const predecessors = edges.filter((edge) => edge.target === node.id).map((edge) => edge.source)
  const producers = nodes.filter((item) => item.id !== node.id)

  return (
    <div className="space-y-2.5 p-3">
      <label className="block">
        <span className="label mb-1 block">{t('workflow.label')}</span>
        <Input value={node.data.label} onChange={(event) => onChange({ label: event.target.value })} />
      </label>

      <label className="block">
        <span className="label mb-1 block">{t('workflow.module')}</span>
        <Select
          value={node.data.module_id}
          onChange={(event) => {
            const next = modules.find((item) => item.module_id === event.target.value)
            const firstCapability = next?.capabilities[0]
            onChange({
              module_id: event.target.value,
              capability: firstCapability?.name ?? '',
              inputs: {},
            })
          }}
        >
          {modules.map((item) => (
            <option key={item.module_id} value={item.module_id} disabled={!item.healthy}>
              {item.module_id}
              {item.version ? ` · v${item.version}` : ''}
            </option>
          ))}
        </Select>
      </label>

      <label className="block">
        <span className="label mb-1 block">{t('workflow.capability')}</span>
        <Select
          value={node.data.capability}
          onChange={(event) => onChange({ capability: event.target.value, inputs: {} })}
        >
          {(module?.capabilities ?? []).map((item) => (
            <option key={item.name} value={item.name}>
              {item.name}
            </option>
          ))}
        </Select>
      </label>

      <div className="border-t border-line pt-2">
        <div className="label mb-1.5">{t('workflow.inputs')}</div>
        {declared.length === 0 ? (
          <p className="text-[10.5px] leading-relaxed text-faint">{t('workflow.no_inputs')}</p>
        ) : (
          <div className="space-y-2">
            {declared.map((name) => {
              const value = node.data.inputs[name]
              const sourceNode = value && 'node' in value ? value.node : ''
              const producer = nodes.find((item) => item.id === sourceNode)
              const producerCapability = producer
                ? findCapability(modules, producer.data.module_id, producer.data.capability)
                : undefined
              const outputs = ['result.json', ...(producerCapability?.outputs ?? [])]
              return (
                <div key={name} className="rounded-sm border border-line bg-surface-2 p-2">
                  <div className="mb-1.5 font-mono text-[10px] text-accent">{name}</div>
                  <div className="grid gap-1.5">
                    <Select
                      value={sourceNode}
                      onChange={(event) =>
                        onChange({
                          inputs: {
                            ...node.data.inputs,
                            [name]: { node: event.target.value, output: 'result.json' },
                          },
                        })
                      }
                    >
                      <option value="">— {t('workflow.input_upstream')} —</option>
                      {producers.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.data.label} ({item.id})
                        </option>
                      ))}
                    </Select>
                    {sourceNode ? (
                      <Select
                        value={value && 'output' in value ? value.output : 'result.json'}
                        onChange={(event) =>
                          onChange({
                            inputs: {
                              ...node.data.inputs,
                              [name]: { node: sourceNode, output: event.target.value },
                            },
                          })
                        }
                        title={t('workflow.input_output')}
                      >
                        {outputs.map((item) => (
                          <option key={item} value={item}>
                            {item}
                          </option>
                        ))}
                      </Select>
                    ) : null}
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      <div className="border-t border-line pt-2">
        <div className="label mb-1">{t('workflow.dependencies')}</div>
        {predecessors.length === 0 ? (
          <p className="text-[10.5px] text-faint">{t('workflow.dependencies_empty')}</p>
        ) : (
          <div className="flex flex-wrap gap-1">
            {predecessors.map((id) => {
              const item = nodes.find((candidate) => candidate.id === id)
              return (
                <span
                  key={id}
                  className="rounded-xs border border-line px-1.5 py-0.5 font-mono text-3xs text-muted"
                >
                  {item?.data.label ?? id}
                </span>
              )
            })}
          </div>
        )}
      </div>

      <div className="border-t border-line pt-2 font-mono text-3xs text-faint">{node.id}</div>
    </div>
  )
}

/* ---------------------------------------------------------------------------
   run views
--------------------------------------------------------------------------- */

function RunStrip({
  run,
  onSelect,
  selectedId,
}: {
  run: WorkflowRun
  onSelect: (id: string) => void
  selectedId: string | null
}) {
  const { t, i18n } = useTranslation()
  const now = Date.now()
  return (
    <Panel>
      <div className="panel-head">
        <h2 className="label">{t('workflow.run_panel')}</h2>
        <span className="flex items-center gap-1.5">
          <span className="font-mono text-3xs text-faint">{run.run_id}</span>
          <span data-testid="run-verdict">
            <VerdictChip verdict={(run.verdict as never) ?? null} />
          </span>
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 font-mono text-3xs text-faint">
        <span data-testid="run-state">{run.state}</span>
        <span>
          {t('workflow.run_counts', {
            // Live counts from the node list: `counts` on the task record is
            // only filled in when the run finishes, and a running workflow that
            // says "0 done" while nodes are finishing is just wrong.
            ok: run.nodes.filter((node) => node.state === 'succeeded').length,
            failed: run.nodes.filter((node) => node.state === 'failed').length,
            skipped: run.nodes.filter((node) => node.state === 'skipped').length,
          })}
        </span>
        <span title={run.started_at}>{formatRelativeShort(run.started_at, i18n.language, now)}</span>
        {run.running ? <span className="text-accent">{t('workflow.running_hint')}</span> : null}
      </div>
      <ul className="divide-y divide-[color:var(--line-soft)] border-t border-line">
        {run.nodes.map((node) => (
          <li key={node.node_id}>
            <button
              type="button"
              onClick={() => onSelect(node.node_id)}
              className={cn(
                'flex w-full items-center gap-2 px-3 py-1.5 text-left transition-colors duration-120 hover:bg-surface-2',
                node.node_id === selectedId && 'bg-surface-2',
              )}
            >
              <ToneDot tone={STATE_TONE[node.state]} />
              <span className="min-w-0 flex-1 truncate text-[11.5px] text-ink-2">{node.label}</span>
              <span className="font-mono text-3xs text-faint">
                {node.state === 'succeeded' || node.state === 'failed'
                  ? formatDuration(node.duration_ms)
                  : t(`workflow.node_state.${node.state}`)}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </Panel>
  )
}

function NodeResult({ node }: { node: WorkflowRun['nodes'][number] }) {
  const { t } = useTranslation()
  const detail = node.detail
  return (
    <Panel>
      <div className="panel-head">
        <h2 className="label">{node.label}</h2>
        <VerdictChip verdict={(node.verdict as never) ?? null} />
      </div>
      <div className="space-y-2.5 p-3">
        <dl className="grid grid-cols-2 gap-2 font-mono text-3xs">
          <div>
            <dt className="text-faint">{t('workflow.run_state')}</dt>
            <dd className="mt-0.5 flex items-center gap-1 text-ink-2">
              <ToneDot tone={STATE_TONE[node.state]} />
              {t(`workflow.node_state.${node.state}`)}
            </dd>
          </div>
          <div>
            <dt className="text-faint">{t('workflow.duration')}</dt>
            <dd className="mt-0.5 text-ink-2">{formatDuration(node.duration_ms)}</dd>
          </div>
          <div className="col-span-2">
            <dt className="text-faint">{t('workflow.node_task')}</dt>
            <dd className="mt-0.5 break-all text-ink-2">{node.task_id ?? '—'}</dd>
          </div>
        </dl>

        {node.reason ? (
          <p className="rounded-sm border border-line bg-surface-2 px-2 py-1.5 text-[10.5px] leading-relaxed text-muted">
            <span className="text-faint">{node.state === 'skipped' ? t('workflow.skipped_reason') : t('workflow.fail_reason')}: </span>
            {node.reason}
          </p>
        ) : null}

        {node.error ? (
          <p className="rounded-sm border border-[rgba(255,107,116,.3)] bg-[rgba(255,107,116,.05)] px-2 py-1.5 font-mono text-3xs leading-relaxed text-fail">
            {node.error}
          </p>
        ) : null}

        {detail ? (
          <>
            {Object.keys(detail.inputs).length > 0 ? (
              <div>
                <div className="label mb-1">{t('workflow.node_inputs_consumed')}</div>
                <ul className="space-y-0.5">
                  {Object.entries(detail.inputs).map(([name, path]) => (
                    <li key={name} className="flex items-baseline gap-1.5 font-mono text-3xs">
                      <span className="text-accent">{name}</span>
                      <span className="min-w-0 break-all text-muted">{path}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            <div>
              <div className="label mb-1">{t('workflow.findings')}</div>
              {detail.rows.length === 0 ? (
                <p className="text-[10.5px] text-faint">—</p>
              ) : (
                <ul className="space-y-1">
                  {detail.rows.map((row) => (
                    <li key={row.key} className="border-l border-line pl-2">
                      <span className="flex items-center gap-1.5">
                        <VerdictChip verdict={(row.status as never) ?? null} />
                        <span className="min-w-0 flex-1 truncate text-[11px] text-ink-2">{row.title}</span>
                      </span>
                      <span className="mt-0.5 block text-[10px] leading-relaxed text-faint">{row.summary}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div>
              <div className="label mb-1">{t('workflow.evidence')}</div>
              {detail.evidence.length === 0 ? (
                <p className="text-[10.5px] text-faint">—</p>
              ) : (
                <ul className="space-y-0.5">
                  {detail.evidence.map((item) => (
                    <li key={item.evidence_id} className="flex items-baseline gap-1.5 font-mono text-3xs">
                      <span className={item.integrity === 'ok' ? 'text-pass' : 'text-fail'}>
                        {item.integrity === 'ok' ? '✓' : '!'}
                      </span>
                      <span className="min-w-0 break-all text-muted">{item.path}</span>
                      <span className="shrink-0 text-faint">{item.evidence_id.slice(4, 12)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <NodeEvents events={detail.events} total={detail.events_total} />
          </>
        ) : (
          <p className="text-[10.5px] leading-relaxed text-faint">{t('workflow.no_detail')}</p>
        )}
      </div>
    </Panel>
  )
}

function NodeEvents({ events, total }: { events: TaskEvent[]; total: number }) {
  const { t } = useTranslation()
  if (!events.length) return null
  return (
    <div>
      <div className="label mb-1 flex items-center justify-between">
        <span>{t('workflow.events')}</span>
        <span className="font-mono normal-case text-faint">
          {events.length}/{total}
        </span>
      </div>
      <ul className="space-y-0.5 font-mono text-3xs">
        {events.slice(-12).map((event, index) => (
          <li key={`${event.seq ?? index}-${event.type}`} className="flex items-baseline gap-1.5">
            <span className="shrink-0 text-faint">{event.at.slice(11, 19)}</span>
            <span className={event.level === 'error' ? 'text-fail' : 'text-muted'}>{event.type}</span>
            <span className="min-w-0 truncate text-faint">{event.summary}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/* ---------------------------------------------------------------------------
   helpers
--------------------------------------------------------------------------- */

function stateTone(run: { state: string; verdict: string | null }): Tone {
  if (run.state === 'running' || run.state === 'queued') return 'accent'
  if (run.verdict) return verdictTone(run.verdict)
  return run.state === 'failed' ? 'fail' : 'skip'
}

function nextNodeId(existing: string[]): string {
  let index = existing.length + 1
  while (existing.includes(`n${index}`)) index += 1
  return `n${index}`
}

function findCapability(
  modules: ModuleInfo[],
  moduleId: string,
  capability: string,
): Capability | undefined {
  return modules
    .find((item) => item.module_id === moduleId)
    ?.capabilities.find((item) => item.name === capability)
}

function describe(error: unknown): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error) return error.message
  return String(error)
}

function extractProblems(error: unknown): Array<{ node?: string; message: string }> {
  if (!(error instanceof ApiError)) return []
  const detail = error.detail
  if (!detail || typeof detail !== 'object' || !('problems' in detail)) return []
  const problems = (detail as { problems?: unknown }).problems
  if (!Array.isArray(problems)) return []
  const out: Array<{ node?: string; message: string }> = []
  for (const item of problems) {
    if (!item || typeof item !== 'object') continue
    const record = item as { message?: string; node?: string; code?: string }
    out.push({
      node: record.node,
      message: record.message ?? record.code ?? String(item),
    })
  }
  return out
}
