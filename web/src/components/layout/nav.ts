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
      { to: '/context', key: 'context', icon: Layers },
      { to: '/artifacts', key: 'artifacts', icon: FolderTree },
    ],
  },
  {
    key: 'group_explore',
    items: [
      { to: '/constellation', key: 'constellation', icon: Orbit },
      { to: '/trends', key: 'trends', icon: Activity },
    ],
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
