// Translations for server components (pages, layout, components without "use client").

import { DEFAULT_LOCALE } from "@/config";
import en from "@/i18n/messages/en.json";
import { translate, type Messages, type TranslateFn } from "@/i18n/translate";

/** Messages of each supported language. Adding French = importing fr.json and adding it here. */
const MESSAGES: Record<typeof DEFAULT_LOCALE, Messages> = { en };

/** Messages of the current language: also handed to client components by I18nProvider. */
export function getMessages(): Messages {
  return MESSAGES[DEFAULT_LOCALE];
}

/** Translation function of the current language: `const t = getT(); t("app.name")`. */
export function getT(): TranslateFn {
  const messages = getMessages();
  return (key, values) => translate(messages, key, values);
}

/** Language of the current page, for the Intl formats of domain/format.ts. */
export function getLocale(): string {
  return DEFAULT_LOCALE;
}
