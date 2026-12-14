import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  Background,
  BackgroundVariant,
  Handle,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import '@/styles/graph.css'
import { Box, Crosshair, Minus, Plus, Share2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { EmptyState, ErrorState, LoadingLine } from '@/components/ui/feedback'
import { PageHeader, Panel } from '@/components/ui/panel'
import { Button } from '@/components/ui/primitives'
import { api } from '@/lib/api'
import { cn } from '@/lib/cn'
import { formatDateTime } from '@/lib/format'
import { useAsync, useLiveEvents } from '@/lib/hooks'
import { TONE_CLASS, type Tone } from '@/lib/tone'
import type { Constellation, GraphNode } from '@/lib/types'

type GraphNodeData = { node: GraphNode; [key: string]: unknown }

/** Map a server status string onto the five state tones. */
function statusTone(status: string): Tone {
  switch (status) {
    case 'pass':
    case 'succeeded':
    case 'ok':
      return 'pass'
    case 'fail':
    case 'failed':
    case 'broken':
      return 'fail'
    case 'warning':
      return 'warn'
    case 'error':
      return 'error'
    case 'available':
      return 'accent'
    default:
      return 'skip'
  }
}

function AgentNode({ data }: NodeProps<Node<GraphNodeData>>) {
  const tone = statusTone(data.node.status)
  return (
    <div className="op-node op-node--agent">
      <Handle type="target" position={Position.Left} />
      <span className={cn('op-node__mark', TONE_CLASS[tone].dot)} />
      <Span2 title={data.node.sublabel} />
      <Handle type="source" position={Position.Right} />
    </div>
  )
}

function TaskNode({ data }: NodeProps<Node<GraphNodeData>>) {
  const tone = statusTone(data.node.status)
  return (
    <div className="op-node">
      <Handle type="target" position={Position.Left} />
      <span className={cn('op-node__mark op-node__mark--square', TONE_CLASS[tone].dot)} />
      <Span2 title={data.node.sublabel} sub={shortTaskLabel(data.node.label)} />
      <Handle type="source" position={Position.Right} />
    </div>
  )
}

function Span2({ title, sub }: { title: string; sub?: string }) {
  return (
    <span className="min-w-0">
      <span className="op-node__title block">{title}</span>
      {sub ? <span className="op-node__sub block">{sub}</span> : null}
    </span>
  )
}

/** `t-20261214-083007-9d1e` -> `…9d1e`: the suffix is what tells two runs apart. */
function shortTaskLabel(taskId: string): string {
  return taskId.length > 10 ? `…${taskId.slice(-4)}` : taskId
}

const NODE_TYPES = { agent: AgentNode, task: TaskNode }

/** Radial layout: agents inside, tasks outside. Deterministic, no layout engine. */
function layout(graph: Constellation): { nodes: Node<GraphNodeData>[]; edges: Edge[] } {
  const agents = graph.nodes.filter((node) => node.kind === 'agent')
  const tasks = graph.nodes.filter((node) => node.kind === 'task')

  // Keep the graph compact: a wide ring makes fitView zoom out, and a zoomed-out
  // graph is unreadable no matter how nice the node design is.
  const innerRadius = agents.length <= 1 ? 0 : Math.max(120, agents.length * 22)
  const outerRadius = Math.max(210, tasks.length * 11)

  const positioned = new Map<string, { x: number; y: number }>()

  agents.forEach((node, index) => {
    if (innerRadius === 0) {
      positioned.set(node.id, { x: 0, y: 0 })
      return
    }
    const angle = (index / agents.length) * Math.PI * 2 - Math.PI / 2
    positioned.set(node.id, {
      x: Math.cos(angle) * innerRadius,
      y: Math.sin(angle) * innerRadius,
    })
  })

  tasks.forEach((node, index) => {
    const offset = agents.length === 1 ? -Math.PI / 2 : index * 0.06
    const angle = (index / Math.max(1, tasks.length)) * Math.PI * 2 - Math.PI / 2 + offset
    const radius = outerRadius + (index % 3) * 20
    positioned.set(node.id, {
      x: Math.cos(angle) * radius,
      y: Math.sin(angle) * radius,
    })
  })

  const nodes: Node<GraphNodeData>[] = graph.nodes.map((node) => ({
    id: node.id,
    type: node.kind,
    position: positioned.get(node.id) ?? { x: 0, y: 0 },
    data: { node },
    draggable: true,
  }))

  const edges: Edge[] = graph.edges.map((edge) => ({
    id: edge.id,
    source: edge.source,
    target: edge.target,
    type: 'straight',
    style: {
      stroke: edge.kind === 'handoff' ? 'rgba(169,155,240,.42)' : 'rgba(150,172,200,.22)',
      strokeWidth: 1,
      strokeDasharray: edge.kind === 'handoff' ? '4 3' : undefined,
    },
  }))

  return { nodes, edges }
}

function DetailCard({ node, onClose }: { node: GraphNode; onClose: () => void }) {
  const { t } = useTranslation()
  const tone = statusTone(node.status)
  const detail = node.detail as Record<string, unknown>
  const capabilities = Array.isArray(detail.capabilities) ? (detail.capabilities as string[]) : []

  return (
    <div className="w-[260px] rounded-md border border-line-hard bg-surface/95 p-3 backdrop-blur-sm">
      <div className="mb-2 flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="label mb-1">{t('constellation.detail')}</div>
          <div className="truncate font-mono text-[11.5px] text-ink">{node.label}</div>
          <div className="truncate font-mono text-[10px] text-faint">{node.sublabel}</div>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="shrink-0 rounded-xs px-1 text-faint transition-colors duration-120 hover:text-ink"
          aria-label={t('common.close')}
        >
          ×
        </button>
      </div>

      <dl className="space-y-1.5 font-mono text-[10px]">
        <div className="flex justify-between gap-2">
          <dt className="text-faint">{t('constellation.kind')}</dt>
          <dd className="text-ink-2">{node.kind}</dd>
        </div>
        <div className="flex justify-between gap-2">
          <dt className="text-faint">{t('constellation.status')}</dt>
          <dd className={TONE_CLASS[tone].text}>{node.status}</dd>
        </div>
        {capabilities.length > 0 ? (
          <div className="flex justify-between gap-2">
            <dt className="text-faint">{t('agents.capabilities')}</dt>
            <dd className="truncate text-ink-2">{capabilities.join(', ')}</dd>
          </div>
        ) : null}
      </dl>

      <div className="mt-2.5 border-t border-line pt-2">
        {node.kind === 'task' ? (
          <Link
            to={`/tasks/${node.label}`}
            className="font-mono text-[10.5px] text-accent transition-opacity duration-120 hover:opacity-80"
          >
            {t('constellation.open_task')} →
          </Link>
        ) : (
          <Link
            to="/agents"
            className="font-mono text-[10.5px] text-accent transition-opacity duration-120 hover:opacity-80"
          >
            {t('constellation.open_agent')} →
          </Link>
        )}
      </div>
    </div>
  )
}

function Canvas({ graph }: { graph: Constellation }) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const { fitView, zoomIn, zoomOut } = useReactFlow()
  const [selected, setSelected] = useState<GraphNode | null>(null)
  const built = useMemo(() => layout(graph), [graph])

  // The first fitView can run before the canvas has its final height, which
  // leaves the graph pinned to a corner. Re-fit once the layout has settled.
  useEffect(() => {
    const timer = window.setTimeout(() => fitView({ padding: 0.16, maxZoom: 1.1 }), 120)
    return () => window.clearTimeout(timer)
  }, [fitView, graph.generated_at])

  const agents = graph.nodes.filter((node) => node.kind === 'agent')
  const tasks = graph.nodes.filter((node) => node.kind === 'task')
  const handoffs = graph.edges.filter((edge) => edge.kind === 'handoff')

  return (
    <div className="relative h-[calc(100vh-232px)] min-h-[520px] overflow-hidden rounded-md border border-line bg-surface/40">
      <ReactFlow
        nodes={built.nodes}
        edges={built.edges}
        nodeTypes={NODE_TYPES}
        nodeOrigin={[0.5, 0.5]}
        fitView
        fitViewOptions={{ padding: 0.16, maxZoom: 1.1 }}
        minZoom={0.4}
        maxZoom={1.8}
        proOptions={{ hideAttribution: false }}
        onNodeClick={(_, node) => setSelected((node.data as GraphNodeData).node)}
        onPaneClick={() => setSelected(null)}
        onNodeDoubleClick={(_, node) => {
          const data = (node.data as GraphNodeData).node
          if (data.kind === 'task') navigate(`/tasks/${data.label}`)
        }}
      >
        <Background variant={BackgroundVariant.Dots} gap={26} size={1} color="rgba(150,172,200,.20)" />
      </ReactFlow>

      {/* left rail: counts + legend */}
      <div className="pointer-events-none absolute left-3 top-3 w-[196px] space-y-2">
        <div className="pointer-events-auto rounded-md border border-line bg-surface/92 p-2.5 backdrop-blur-sm">
          <div className="label mb-2">{t('constellation.legend')}</div>
          <div className="space-y-1.5 font-mono text-[10px]">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-muted">
                <Box size={10} className="text-accent" aria-hidden />
                {t('constellation.agents')}
              </span>
              <span className="tabular-nums text-ink-2">{agents.length}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-muted">
                <span className="h-[5px] w-[5px] rounded-[1px] bg-skip" />
                {t('constellation.tasks')}
              </span>
              <span className="tabular-nums text-ink-2">{tasks.length}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-muted">
                <Share2 size={10} className="text-error" aria-hidden />
                {t('constellation.edges')}
              </span>
              <span className="tabular-nums text-ink-2">{graph.edges.length}</span>
            </div>
            {handoffs.length > 0 ? (
              <div className="flex items-center justify-between text-[9.5px]">
                <span className="text-faint">{t('constellation.legend_edge_handoff')}</span>
                <span className="tabular-nums text-ink-2">{handoffs.length}</span>
              </div>
            ) : null}
          </div>

          <div className="mt-2.5 grid grid-cols-2 gap-x-2 gap-y-1 border-t border-line pt-2">
            {(['pass', 'warn', 'fail', 'error', 'skip'] as Tone[]).map((tone) => (
              <span key={tone} className="flex min-w-0 items-center gap-1">
                <span className={cn('h-[5px] w-[5px] rounded-full', TONE_CLASS[tone].dot)} />
                <span className="truncate font-mono text-[9px] text-faint">
                  {t(`status.${toneToVerdict(tone)}`)}
                </span>
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* right: zoom controls */}
      <div className="absolute right-3 top-3 flex flex-col gap-1">
        <ZoomButton onClick={() => zoomIn()} label={t('constellation.zoom_in')}>
          <Plus size={13} />
        </ZoomButton>
        <ZoomButton onClick={() => zoomOut()} label={t('constellation.zoom_out')}>
          <Minus size={13} />
        </ZoomButton>
        <ZoomButton onClick={() => fitView({ padding: 0.16, maxZoom: 1.1 })} label={t('constellation.fit')}>
          <Crosshair size={13} />
        </ZoomButton>
        <span
          className="mt-1 rounded-sm border border-dashed border-line-hard px-1.5 py-1 text-center font-mono text-[9px] uppercase tracking-[0.08em] text-faint/70"
          title={t('constellation.view_3d')}
        >
          3D
        </span>
      </div>

      {selected ? (
        <div className="absolute bottom-3 right-3">
          <DetailCard node={selected} onClose={() => setSelected(null)} />
        </div>
      ) : null}

      <div className="pointer-events-none absolute bottom-3 left-3 font-mono text-[9.5px] text-faint/70">
        {t('constellation.only_real')} · {formatDateTime(graph.generated_at, i18n.language)}
      </div>
    </div>
  )
}

function toneToVerdict(tone: Tone): string {
  const map: Record<string, string> = {
    pass: 'PASS',
    warn: 'WARNING',
    fail: 'FAIL',
    error: 'ERROR',
    skip: 'SKIPPED',
  }
  return map[tone] ?? 'SKIPPED'
}

function ZoomButton({
  onClick,
  label,
  children,
}: {
  onClick: () => void
  label: string
  children: ReactNode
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

export function ConstellationPage() {
  const { t } = useTranslation()
  const constellation = useAsync(() => api.constellation(), [])
  useLiveEvents(() => constellation.refresh(), {}, [constellation.refresh])

  if (constellation.loading) return <LoadingLine />
  if (constellation.error) return <ErrorState error={constellation.error} onRetry={constellation.refresh} />

  const graph = constellation.data!

  return (
    <div className="space-y-4">
      <PageHeader
        kicker={t('constellation.kicker')}
        title={t('constellation.title')}
        subtitle={t('constellation.subtitle')}
        actions={
          <>
            <span className="flex items-center gap-1.5 font-mono text-[10px] text-faint">
              <span className="h-[5px] w-[5px] rounded-full bg-pass" />
              {t('constellation.view_2d')}
            </span>
            <Button size="sm" disabled title={t('constellation.view_3d')}>
              {t('constellation.view_3d')}
            </Button>
          </>
        }
      />

      {graph.nodes.length === 0 ? (
        <Panel>
          <EmptyState title={t('constellation.empty')} hint={t('constellation.empty_hint')} />
        </Panel>
      ) : (
        <ReactFlowProvider>
          <Canvas graph={graph} />
        </ReactFlowProvider>
      )}
    </div>
  )
}

