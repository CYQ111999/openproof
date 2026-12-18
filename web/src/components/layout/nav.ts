import {
  Activity,
  Bot,
  FileCheck2,
  FileText,
  FolderTree,
  LayoutDashboard,
  GitBranch,
  Sparkles,
  Layers,
  ListTodo,
  Map,
  MessagesSquare,
  Orbit,
  PlugZap,
  Settings2,
  ShieldCheck,
  Workflow,
  type LucideIcon,
} from 'lucide-react'

export interface NavItem {
  /** Route path. */
  to: string
  /** Translation key under `nav.`. */
  key: string
  icon: LucideIcon
  /** Shown as a small mono suffix, e.g. a live count. */
  meta?: 'taskCount' | 'agentCount' | 'brokenEvidence'
}

export interface NavGroup {
  key: string
  items: NavItem[]
}

/**
 * The whole navigation in one table.
 *
 * Sidebar, breadcrumbs, command palette and the 404 page all read from here, so
 * adding a page cannot produce a link that only exists in one of them.
 */
export const NAV: NavGroup[] = [
  {
    key: 'group_overview',
    items: [
      { to: '/', key: 'dashboard', icon: LayoutDashboard },
      { to: '/goal', key: 'goal', icon: Sparkles },
      { to: '/governance', key: 'governance', icon: GitBranch },
    ],
  },
  {
    key: 'group_operate',
    items: [
      { to: '/tasks', key: 'tasks', icon: ListTodo, meta: 'taskCount' },
      { to: '/agents', key: 'agents', icon: Bot, meta: 'agentCount' },
      { to: '/collaboration', key: 'collaboration', icon: MessagesSquare },
      { to: '/connectors', key: 'connectors', icon: PlugZap },
    ],
  },
  {
    key: 'group_verify',
    items: [
      { to: '/verification', key: 'verification', icon: ShieldCheck },
      { to: '/evidence', key: 'evidence', icon: FileCheck2, meta: 'brokenEvidence' },
      { to: '/reports', key: 'reports', icon: FileText },
    ],
  },
  {
    key: 'group_build',
    items: [
      { to: '/workflow', key: 'workflow', icon: Workflow },
      { to: '/artifacts', key: 'artifacts', icon: FolderTree },
    ],
  },
  {
    key: 'group_explore',
    items: [
      { to: '/constellation', key: 'constellation', icon: Orbit },
      { to: '/trends', key: 'trends', icon: Activity },
      { to: '/module-map', key: 'module_map', icon: Map },
    ],
  },
  {
    // Design previews live apart from shipped capabilities. Context has no
    // API behind it; keeping it in a Labs group stops it reading as delivered.
    key: 'group_labs',
    items: [{ to: '/context', key: 'context', icon: Layers }],
  },
]

export const SETTINGS_ITEM: NavItem = { to: '/settings', key: 'settings', icon: Settings2 }

export const FLAT_NAV: NavItem[] = [
  ...NAV.flatMap((group) => group.items),
  SETTINGS_ITEM,
]

export function titleFor(pathname: string, translate: (key: string) => string): string {
  const exact = FLAT_NAV.find((item) => item.to === pathname)
  if (exact) return translate(`nav.${exact.key}`)
  const prefix = FLAT_NAV.filter((item) => item.to !== '/' && pathname.startsWith(item.to)).sort(
    (a, b) => b.to.length - a.to.length,
  )[0]
  if (prefix) return translate(`nav.${prefix.key}`)
  return translate('nav.dashboard')
}

/**
 * Map a route to the 30-second explainer copy.
 *
 * The nav table stays the single source of truth: exact routes use their nav
 * key, nested routes inherit the nearest parent, and the one detail route gets
 * its own entry. Unknown routes get `not_found` instead of silently showing
 * another page's explanation.
 */
export function capabilityKeyFor(pathname: string): string {
  if (/^\/tasks\/[^/]+/.test(pathname)) return 'task_detail'
  const exact = FLAT_NAV.find((item) => item.to === pathname)
  if (exact) return exact.key
  const prefix = FLAT_NAV.filter((item) => item.to !== '/' && pathname.startsWith(item.to)).sort(
    (a, b) => b.to.length - a.to.length,
  )[0]
  return prefix ? prefix.key : 'not_found'
}
