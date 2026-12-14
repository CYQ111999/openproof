import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, CornerDownLeft, Search } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { FLAT_NAV } from './nav'
import { VerdictChip } from '@/components/ui/status'
import { Kbd } from '@/components/ui/primitives'
import { api } from '@/lib/api'
import { cn } from '@/lib/cn'
import { toggleLanguage } from '@/lib/i18n'
import type { TaskSummary } from '@/lib/types'

interface Row {
  id: string
  group: 'pages' | 'tasks' | 'actions'
  label: string
  hint?: string
  task?: TaskSummary
  run: () => void
}

/**
 * Command palette (Ctrl/Cmd+K).
 *
 * Tasks come from the real task endpoint, so jumping to a task by id is a real
 * navigation, not a mock. There is no fuzzy scoring library: prefix and
 * substring matches on a few dozen rows is the whole requirement.
 */
export function CommandPalette({
  open,
  onClose,
}: {
  open: boolean
  onClose: () => void
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [tasks, setTasks] = useState<TaskSummary[]>([])
  const [active, setActive] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)
  const listRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) {
      setQuery('')
      setActive(0)
      return
    }
    const timer = window.setTimeout(() => inputRef.current?.focus(), 20)
    let cancelled = false
    api
      .tasks({ limit: 100 })
      .then((response) => {
        if (!cancelled) setTasks(response.items)
      })
      .catch(() => {
        if (!cancelled) setTasks([])
      })
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [open])

  const rows = useMemo<Row[]>(() => {
    const needle = query.trim().toLowerCase()
    const pages: Row[] = FLAT_NAV.map((item): Row => ({
      id: `page:${item.to}`,
      group: 'pages',
      label: t(`nav.${item.key}`),
      hint: item.to,
      run: () => navigate(item.to),
    })).filter((row) => !needle || row.label.toLowerCase().includes(needle) || row.hint!.includes(needle))

    const matchedTasks: Row[] = tasks
      .filter((task) => {
        if (!needle) return true
        return (
          task.task_id.toLowerCase().includes(needle) ||
          task.module_id.toLowerCase().includes(needle) ||
          task.subject_label.toLowerCase().includes(needle)
        )
      })
      .slice(0, 6)
      .map((task): Row => ({
        id: `task:${task.task_id}`,
        group: 'tasks',
        label: task.task_id,
        hint: `${task.module_id} · ${task.subject_label}`,
        task,
        run: () => navigate(`/tasks/${task.task_id}`),
      }))

    const actions: Row[] = ([
      {
        id: 'action:lang',
        group: 'actions',
        label: t('palette.toggle_lang'),
        hint: 'LANG',
        run: () => toggleLanguage(),
      },
      {
        id: 'action:settings',
        group: 'actions',
        label: t('palette.open_settings'),
        hint: '/settings',
        run: () => navigate('/settings'),
      },
    ] as Row[]).filter((row) => !needle || row.label.toLowerCase().includes(needle))

    return [...pages, ...matchedTasks, ...actions]
  }, [query, tasks, navigate, t])

  useEffect(() => {
    setActive(0)
  }, [query])

  useEffect(() => {
    if (!open) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        onClose()
        return
      }
      if (event.key === 'ArrowDown') {
        event.preventDefault()
        setActive((index) => Math.min(rows.length - 1, index + 1))
      }
      if (event.key === 'ArrowUp') {
        event.preventDefault()
        setActive((index) => Math.max(0, index - 1))
      }
      if (event.key === 'Enter') {
        event.preventDefault()
        const row = rows[active]
        if (row) {
          row.run()
          onClose()
        }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, rows, active, onClose])

  useEffect(() => {
    const node = listRef.current?.querySelector<HTMLElement>(`[data-index="${active}"]`)
    node?.scrollIntoView({ block: 'nearest' })
  }, [active])

  if (!open) return null

  let cursor = -1
  const groupLabel: Record<Row['group'], string> = {
    pages: t('palette.pages'),
    tasks: t('palette.tasks'),
    actions: t('palette.actions'),
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-[rgba(4,6,9,.66)] px-4 pt-[12vh] backdrop-blur-[2px]"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
      role="dialog"
      aria-modal="true"
      aria-label={t('nav.search')}
    >
      <div className="w-full max-w-[560px] overflow-hidden rounded-md border border-line-hard bg-surface shadow-[0_24px_60px_rgba(0,0,0,.55)]">
        <div className="flex items-center gap-2.5 border-b border-line px-3.5 py-2.5">
          <Search size={14} className="shrink-0 text-faint" aria-hidden />
          <input
            ref={inputRef}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={t('palette.placeholder')}
            className="h-5 w-full bg-transparent text-[13px] text-ink placeholder:text-faint focus:outline-none"
          />
          <Kbd>esc</Kbd>
        </div>

        <div ref={listRef} className="scroll-area max-h-[52vh] py-1.5">
          {rows.length === 0 ? (
            <div className="px-3.5 py-6 text-center text-[12px] text-faint">{t('palette.no_match')}</div>
          ) : null}
          {rows.map((row, index) => {
            const showGroup = row.group !== rows[index - 1]?.group
            cursor += 1
            const isActive = cursor === active
            return (
              <div key={row.id}>
                {showGroup ? (
                  <div className="px-3.5 pb-1 pt-2 font-mono text-[9px] uppercase tracking-[0.14em] text-faint/80">
                    {groupLabel[row.group]}
                  </div>
                ) : null}
                <button
                  type="button"
                  data-index={cursor}
                  onMouseEnter={() => setActive(cursor)}
                  onClick={() => {
                    row.run()
                    onClose()
                  }}
                  className={cn(
                    'flex w-full items-center gap-2.5 px-3.5 py-1.5 text-left transition-colors duration-120',
                    isActive ? 'bg-surface-3' : 'hover:bg-surface-2',
                  )}
                >
                  {row.task ? (
                    <VerdictChip verdict={row.task.verdict} className="shrink-0" />
                  ) : (
                    <ArrowRight
                      size={12}
                      className={cn('shrink-0', isActive ? 'text-accent' : 'text-faint')}
                      aria-hidden
                    />
                  )}
                  <span className="min-w-0 flex-1">
                    <span
                      className={cn(
                        'block truncate',
                        row.task ? 'font-mono text-[11.5px]' : 'text-[12.5px]',
                        isActive ? 'text-ink' : 'text-ink-2',
                      )}
                    >
                      {row.label}
                    </span>
                    {row.hint ? (
                      <span className="mt-0.5 block truncate font-mono text-[10px] text-faint">
                        {row.hint}
                      </span>
                    ) : null}
                  </span>
                  {isActive ? <CornerDownLeft size={11} className="shrink-0 text-faint" aria-hidden /> : null}
                </button>
              </div>
            )
          })}
        </div>

        <div className="flex items-center gap-4 border-t border-line px-3.5 py-2 font-mono text-[10px] text-faint">
          <span>{t('palette.hint_navigate')}</span>
          <span>{t('palette.hint_open')}</span>
          <span className="ml-auto">{t('palette.hint_close')}</span>
        </div>
      </div>
    </div>
  )
}
