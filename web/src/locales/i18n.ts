import en from './en.json';
import traditionalChinese from './zh-Hant.json';
import simplifiedChinese from './zh-Hans.json';

type MessageKey = keyof typeof en;
const messages: Record<string, Record<MessageKey, string>> = {
  en,
  'zh-Hant': traditionalChinese,
  'zh-Hans': simplifiedChinese,
};

function preferredLocale(): string {
  const saved = localStorage.getItem('petsktv.locale');
  if (saved && Object.hasOwn(messages, saved)) return saved;
  for (const language of navigator.languages) {
    if (Object.hasOwn(messages, language)) return language;
    const [primary, scriptOrRegion] = language.toLowerCase().split('-');
    if (primary === 'zh') return ['hans', 'cn', 'sg', 'my'].includes(scriptOrRegion ?? '') ? 'zh-Hans' : 'zh-Hant';
  }
  return 'en';
}

export const currentLocale = preferredLocale();
document.documentElement.lang = currentLocale;

export function t(key: MessageKey, values: Readonly<Record<string, string | number>> = {}): string {
  const message = messages[currentLocale]?.[key] ?? en[key];
  return message.replace(/\{(\w+)\}/g, (placeholder, parameter: string) => String(values[parameter] ?? placeholder));
}

export function setLocale(locale: string): void {
  if (!Object.hasOwn(messages, locale) || locale === currentLocale) return;
  localStorage.setItem('petsktv.locale', locale);
  location.reload();
}

declare module 'vue' {
  interface ComponentCustomProperties {
    t: typeof t;
  }
}
