// Translations for server components (pages, layout, components without "use client").

import { DEFAULT_LOCALE } from "@/config";
import en from "@/i18n/messages/en.json";
import { translate, type MessageKey, type Messages } from "@/i18n/translate";

/** Messages of each supported language. Adding French = importing fr.json and adding it here. */
const MESSAGES: Record<typeof DEFAULT_LOCALE, Messages> = { en };

/** Translation function of the current language: `const t = getT(); t("app.name")`. */
export function getT(): (key: MessageKey) => string {
  const messages = MESSAGES[DEFAULT_LOCALE];
  return (key) => translate(messages, key);
}

/** Language of the current page, for the Intl formats of domain/format.ts. */
export function getLocale(): string {
  return DEFAULT_LOCALE;
}
