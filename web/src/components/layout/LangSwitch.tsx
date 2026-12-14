import { useTranslation } from 'react-i18next'

import { Segmented } from '@/components/ui/tabs'
import { LANGUAGE_LABEL, LANGUAGES, setLanguage, type Language } from '@/lib/i18n'

/**
 * Language switch.
 *
 * Both options are always visible and labelled in their own script. A dropdown
 * labelled "中/EN" hides which language you are on; this does not.
 */
export function LangSwitch({ size = 'sm' }: { size?: 'sm' | 'md' }) {
  const { i18n } = useTranslation()
  const current = (LANGUAGES as readonly string[]).includes(i18n.language)
    ? (i18n.language as Language)
    : 'zh-CN'

  return (
    <Segmented<Language>
      size={size}
      value={current}
      onChange={(next) => setLanguage(next)}
      items={LANGUAGES.map((language) => ({
        id: language,
        label: language === 'en' ? 'EN' : '中',
        title: LANGUAGE_LABEL[language],
        disabled: false,
      }))}
    />
  )
}

export function LangSwitchFull() {
  const { i18n } = useTranslation()
  return (
    <div className="flex flex-wrap gap-2">
      {LANGUAGES.map((language) => {
        const active = i18n.language === language
        return (
          <button
            key={language}
            type="button"
            onClick={() => setLanguage(language)}
            className={
              'flex min-w-[128px] flex-col items-start gap-1 rounded-sm border px-3 py-2 text-left transition-colors duration-120 ' +
              (active
                ? 'border-[rgba(78,224,200,.45)] bg-accent-soft text-ink'
                : 'border-line bg-surface-2 text-muted hover:border-line-hard hover:text-ink-2')
            }
          >
            <span className="font-mono text-[11px] uppercase tracking-[0.1em]">
              {language === 'en' ? 'EN' : 'ZH-CN'}
            </span>
            <span className="text-[12px]">{LANGUAGE_LABEL[language]}</span>
          </button>
        )
      })}
    </div>
  )
}
