import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

import en from '../locales/en.json'
import zh from '../locales/zh-CN.json'

export const LANGUAGES = ['zh-CN', 'en'] as const
export type Language = (typeof LANGUAGES)[number]

export const LANGUAGE_LABEL: Record<Language, string> = {
  'zh-CN': '简体中文',
  en: 'English',
}

const STORAGE_KEY = 'openproof.language'

function isLanguage(value: unknown): value is Language {
  return typeof value === 'string' && (LANGUAGES as readonly string[]).includes(value)
}

function initialLanguage(): Language {
  // A shareable link can pin the language: `?lang=en`. This is what the
  // screenshots use, and it is genuinely useful for doc links.
  try {
    const fromUrl = new URLSearchParams(window.location.search).get('lang')
    if (isLanguage(fromUrl)) return fromUrl
  } catch {
    /* no URL API: fall through */
  }
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY)
    if (isLanguage(saved)) return saved
  } catch {
    /* private mode: fall through to the default */
  }
  // Default is Chinese, not the browser locale: the product is built for a
  // Chinese-speaking user first and the switch is one click away.
  return 'zh-CN'
}

void i18n.use(initReactI18next).init({
  resources: {
    'zh-CN': { translation: zh },
    en: { translation: en },
  },
  lng: initialLanguage(),
  fallbackLng: 'zh-CN',
  interpolation: { escapeValue: false },
  returnNull: false,
})

function applyDocumentLanguage(language: string) {
  document.documentElement.lang = language
  document.title = i18n.t('app.name') + ' · ' + i18n.t('app.product')
}

applyDocumentLanguage(i18n.language)

i18n.on('languageChanged', (language) => {
  applyDocumentLanguage(language)
  try {
    window.localStorage.setItem(STORAGE_KEY, language)
  } catch {
    /* storage can be unavailable; the in-memory language still applies */
  }
})

export function setLanguage(language: Language) {
  void i18n.changeLanguage(language)
}

export function toggleLanguage() {
  setLanguage(i18n.language === 'en' ? 'zh-CN' : 'en')
}

export default i18n
