import { BookOpen, Github, Keyboard, Scale, Palette, Server, Languages } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Code } from '@/components/ui/data'
import { PageHeader, Panel } from '@/components/ui/panel'
import { Kbd } from '@/components/ui/primitives'
import { LangSwitchFull } from '@/components/layout/LangSwitch'
import { api } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { useAsync } from '@/lib/hooks'
import type { Health } from '@/lib/types'

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-line-soft py-2 last:border-0">
      <span className="font-mono text-[10.5px] uppercase tracking-[0.08em] text-faint">{label}</span>
      <span className="min-w-0 font-mono text-[11px] text-ink-2">{children}</span>
    </div>
  )
}

export function SettingsPage() {
  const { t, i18n } = useTranslation()
  const health = useAsync<Health>(() => api.health(), [])

  return (
    <div className="space-y-5">
      <PageHeader kicker={t('settings.kicker')} title={t('settings.title')} subtitle={t('settings.subtitle')} />

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title={t('settings.language')} meta={<Languages size={12} className="text-faint" />}>
          <LangSwitchFull />
          <p className="mt-2.5 text-[11px] leading-relaxed text-faint">{t('settings.language_hint')}</p>
          <div className="mt-3 border-t border-line pt-2.5">
            <Row label={t('palette.toggle_lang')}>
              <span className="flex items-center gap-1">
                <Kbd>⌘</Kbd>
                <Kbd>K</Kbd>
              </span>
            </Row>
          </div>
        </Panel>

        <Panel title={t('settings.appearance')} meta={<Palette size={12} className="text-faint" />}>
          <div className="flex items-center gap-3">
            <div className="h-10 w-16 rounded-sm border border-line bg-bg">
              <div className="m-1 h-1 w-4 rounded-xs bg-accent" />
              <div className="mx-1 h-1 w-8 rounded-xs bg-surface-3" />
            </div>
            <div>
              <div className="text-[12.5px] text-ink">Instrument Dark</div>
              <div className="mt-0.5 font-mono text-[10px] text-faint">#06080b · #4ee0c8</div>
            </div>
          </div>
          <p className="mt-2.5 text-[11px] leading-relaxed text-faint">{t('settings.appearance_hint')}</p>
        </Panel>

        <Panel title={t('settings.server')} meta={<Server size={12} className="text-faint" />}>
          <div className="space-y-0">
            <Row label={t('settings.server_status')}>
              <span className="flex items-center gap-1.5">
                <span className={`h-[5px] w-[5px] rounded-full ${health.data?.ok ? 'bg-pass' : 'bg-fail'}`} />
                {health.data?.ok ? t('settings.connected') : t('common.unavailable')}
              </span>
            </Row>
            <Row label={t('settings.server_version')}>{health.data?.version ?? '—'}</Row>
            <Row label={t('settings.server_python')}>{health.data?.python ?? '—'}</Row>
            <Row label={t('settings.server_home')}>
              <Code className="max-w-[240px] truncate">{health.data?.home ?? '—'}</Code>
            </Row>
            <Row label={t('settings.server_started')}>
              {health.data ? formatDateTime(health.data.started_at, i18n.language) : '—'}
            </Row>
          </div>
          <p className="mt-2.5 border-t border-line pt-2.5 text-[11px] leading-relaxed text-faint">
            {t('common.offline_hint')}
          </p>
        </Panel>

        <Panel title={t('settings.shortcuts')} meta={<Keyboard size={12} className="text-faint" />}>
          <div className="space-y-0">
            <Row label={t('settings.shortcut_palette')}>
              <span className="flex items-center gap-1">
                <Kbd>⌘</Kbd>
                <Kbd>K</Kbd>
              </span>
            </Row>
            <Row label={t('settings.shortcut_close')}>
              <Kbd>esc</Kbd>
            </Row>
            <Row label={t('palette.hint_navigate')}>
              <span className="flex items-center gap-1">
                <Kbd>↑</Kbd>
                <Kbd>↓</Kbd>
              </span>
            </Row>
            <Row label={t('palette.hint_open')}>
              <Kbd>↵</Kbd>
            </Row>
          </div>
        </Panel>
      </div>

      <Panel title={t('settings.about')}>
        <p className="max-w-[70ch] text-[12px] leading-[1.7] text-ink-2">{t('settings.about_text')}</p>
        <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-line pt-3 font-mono text-[10.5px]">
          <span className="flex items-center gap-1.5 text-muted">
            <BookOpen size={11} aria-hidden />
            README · docs/
          </span>
          <span className="flex items-center gap-1.5 text-muted">
            <Scale size={11} aria-hidden />
            Apache-2.0
          </span>
          <span className="flex items-center gap-1.5 text-muted">
            <Github size={11} aria-hidden />
            OpenProof contributors
          </span>
          <span className="ml-auto text-faint">
            {t('settings.license')} · graph by React Flow (MIT) · icons by Lucide (ISC)
          </span>
        </div>
      </Panel>
    </div>
  )
}
