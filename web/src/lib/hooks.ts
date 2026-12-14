import { useCallback, useEffect, useRef, useState } from 'react'

import { ApiError } from './api'
import { eventStream, type EventFilter, type UnifiedEvent } from './events'

export interface AsyncState<T> {
  data: T | null
  error: ApiError | null
  loading: boolean
  /** True while a refresh runs but stale data is still on screen. */
  refreshing: boolean
  refresh: () => void
}

/**
 * Load once, refresh on demand.
 *
 * The stale-response guard matters here: filters in the task list fire a new
 * request per keystroke, and without it a slow early response can overwrite a
 * fast later one.
 */
export function useAsync<T>(
  loader: () => Promise<T>,
  deps: unknown[] = [],
  options: { enabled?: boolean } = {},
): AsyncState<T> {
  const enabled = options.enabled !== false
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [loading, setLoading] = useState(enabled)
  const [refreshing, setRefreshing] = useState(false)
  const [nonce, setNonce] = useState(0)
  const run = useRef(0)
  const loaderRef = useRef(loader)
  loaderRef.current = loader

  useEffect(() => {
    if (!enabled) {
      setLoading(false)
      return
    }
    const id = ++run.current
    const first = data === null
    if (first) setLoading(true)
    else setRefreshing(true)

    loaderRef.current()
      .then((value) => {
        if (id !== run.current) return
        setData(value)
        setError(null)
      })
      .catch((cause: unknown) => {
        if (id !== run.current) return
        setError(cause instanceof ApiError
          ? cause
          : new ApiError(0, 'unknown', String(cause)))
      })
      .finally(() => {
        if (id !== run.current) return
        setLoading(false)
        setRefreshing(false)
      })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce, enabled])

  const refresh = useCallback(() => setNonce((n) => n + 1), [])
  return { data, error, loading, refreshing, refresh }
}

/**
 * Subscribe to the one shared event stream.
 *
 * The handler is stored in a ref so a re-render never tears down the socket.
 * `refresh` from useAsync is stable, so pages can depend on a short array of
 * refreshers rather than on inline closures.
 */
export function useLiveEvents(
  handler: (event: UnifiedEvent) => void,
  filter: EventFilter = {},
  deps: unknown[] = [],
): void {
  const ref = useRef(handler)
  ref.current = handler
  const filterKey = `${filter.task_id ?? ''}|${filter.workflow_id ?? ''}|${filter.agent_id ?? ''}|${filter.event_type ?? ''}`
  useEffect(() => {
    // Reconstruct primitive filters from the key so object identity cannot
    // cause a reconnect loop.
    const [taskId, workflowId, agentId, eventType] = filterKey.split('|')
    const active: EventFilter = {
      ...(taskId ? { task_id: taskId } : {}),
      ...(workflowId ? { workflow_id: workflowId } : {}),
      ...(agentId ? { agent_id: agentId } : {}),
      ...(eventType ? { event_type: eventType } : {}),
    }
    return eventStream.subscribe(active, (event) => ref.current(event))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filterKey, ...deps])
}

/** Ticks a counter so relative timestamps ("2m ago") stay honest. */
export function useNow(intervalMs = 30_000): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), intervalMs)
    return () => window.clearInterval(timer)
  }, [intervalMs])
  return now
}
