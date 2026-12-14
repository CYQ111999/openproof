/**
 * One EventSource for the whole workbench.
 *
 * Every page sees the same facts from the same ordered stream. There is no
 * per-page simulation and no per-page polling loop: a page subscribes with an
 * optional filter, and this manager owns the single connection, the cursor,
 * deduplication, reconnect and the polling fallback.
 */

export const EVENT_TYPES = [
  'task.created', 'task.queued', 'task.started', 'task.progress',
  'task.completed', 'task.failed', 'task.cancel_requested', 'task.cancelled',
  'agent.registered', 'agent.status_changed',
  'workflow.started', 'workflow.node.started', 'workflow.node.completed',
  'workflow.node.failed', 'workflow.node.skipped', 'workflow.completed',
  'workflow.failed', 'evidence.created', 'evidence.verified',
  'evidence.integrity_broken', 'verification.completed',
] as const

export interface UnifiedEvent {
  schema_version: string
  event_id: string
  event_type: string
  sequence: number
  timestamp: string
  task_id: string | null
  workflow_id: string | null
  agent_id: string | null
  run_id: string | null
  node_id: string | null
  level: string
  payload: Record<string, unknown>
}

export type EventFilter = {
  task_id?: string
  workflow_id?: string
  agent_id?: string
  event_type?: string
}

type Listener = (event: UnifiedEvent) => void
type Subscription = { filter: EventFilter; listener: Listener }
type Status = 'idle' | 'connecting' | 'live' | 'polling'

const MAX_SEEN = 2000
const MAX_BACKOFF_MS = 15_000
const IDLE_CLOSE_MS = 30_000

function matches(filter: EventFilter, event: UnifiedEvent): boolean {
  if (filter.task_id && event.task_id !== filter.task_id) return false
  if (filter.workflow_id && event.workflow_id !== filter.workflow_id) return false
  if (filter.agent_id && event.agent_id !== filter.agent_id) return false
  if (filter.event_type && event.event_type !== filter.event_type) return false
  return true
}

class EventStreamManager {
  private source: EventSource | null = null
  private subscriptions = new Set<Subscription>()
  private seen = new Set<string>()
  private cursor = 0
  private failures = 0
  private retryTimer: number | null = null
  private pollTimer: number | null = null
  private idleTimer: number | null = null
  private status: Status = 'idle'

  getStatus(): Status {
    return this.status
  }

  subscribe(filter: EventFilter, listener: Listener): () => void {
    const subscription = { filter, listener }
    this.subscriptions.add(subscription)
    if (this.idleTimer !== null) {
      window.clearTimeout(this.idleTimer)
      this.idleTimer = null
    }
    this.start()
    return () => {
      this.subscriptions.delete(subscription)
      if (this.subscriptions.size === 0 && this.idleTimer === null) {
        // Page transitions unsubscribe and resubscribe within milliseconds.
        // Keep the connection warm instead of rebuilding it on every route.
        this.idleTimer = window.setTimeout(() => {
          this.idleTimer = null
          this.stop()
        }, IDLE_CLOSE_MS)
      }
    }
  }

  private start(): void {
    if (this.source || this.pollTimer !== null || this.retryTimer !== null) return
    this.status = 'connecting'
    const source = new EventSource(`/api/events?after=${this.cursor}`)
    this.source = source
    for (const type of EVENT_TYPES) {
      source.addEventListener(type, (raw) => this.accept(raw as MessageEvent))
    }
    source.onopen = () => {
      this.failures = 0
      this.status = 'live'
      this.stopPolling()
    }
    source.onerror = () => {
      // Let the browser reconnect (it sends Last-Event-ID on its own). Only
      // after repeated failures do we switch to bounded replay polling.
      this.failures += 1
      if (this.failures >= 3) {
        this.closeSource()
        this.status = 'polling'
        this.startPolling()
      } else {
        this.status = 'connecting'
      }
    }
  }

  private accept(raw: MessageEvent): void {
    let event: UnifiedEvent
    try {
      event = JSON.parse(raw.data) as UnifiedEvent
    } catch {
      return
    }
    if (!event || typeof event.event_id !== 'string') return
    if (this.seen.has(event.event_id)) return
    this.seen.add(event.event_id)
    if (this.seen.size > MAX_SEEN) {
      this.seen = new Set([...this.seen].slice(-MAX_SEEN))
    }
    if (typeof event.sequence === 'number') {
      this.cursor = Math.max(this.cursor, event.sequence)
    }
    for (const subscription of this.subscriptions) {
      if (matches(subscription.filter, event)) subscription.listener(event)
    }
  }

  private startPolling(): void {
    if (this.pollTimer !== null) return
    const tick = async () => {
      try {
        const response = await fetch(`/api/events/replay?after=${this.cursor}&limit=500`, {
          headers: { Accept: 'application/json' },
        })
        if (!response.ok) throw new Error(String(response.status))
        const body = await response.json() as { events: UnifiedEvent[] }
        for (const event of body.events ?? []) this.accept({ data: JSON.stringify(event) } as MessageEvent)
        if (body.events?.length) {
          this.failures = 0
          this.stopPolling()
          this.scheduleReconnect(0)
        }
      } catch {
        this.failures += 1
      }
    }
    void tick()
    this.pollTimer = window.setInterval(() => void tick(), 2000)
  }

  private stopPolling(): void {
    if (this.pollTimer !== null) {
      window.clearInterval(this.pollTimer)
      this.pollTimer = null
    }
  }

  private scheduleReconnect(delay: number): void {
    this.closeSource()
    if (this.retryTimer !== null) window.clearTimeout(this.retryTimer)
    this.retryTimer = window.setTimeout(() => {
      this.retryTimer = null
      this.start()
    }, delay)
  }

  private closeSource(): void {
    if (this.source) {
      this.source.close()
      this.source = null
    }
  }

  private stop(): void {
    this.closeSource()
    this.stopPolling()
    if (this.retryTimer !== null) {
      window.clearTimeout(this.retryTimer)
      this.retryTimer = null
    }
    this.status = 'idle'
  }

  /** Exposed for tests and diagnostics; not used to fake any state. */
  simulateFailureForTest(): void {
    this.failures += 1
    if (this.source) this.source.onerror?.(new Event('error'))
  }

  backoffMs(): number {
    return Math.min(MAX_BACKOFF_MS, 1000 * 2 ** Math.min(this.failures, 4))
  }
}

export const eventStream = new EventStreamManager()
