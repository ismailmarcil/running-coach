// Translations in client components: the counterpart of getT() and getLocale() (i18n/server.ts).

import { useContext } from "react";

import { I18nContext, type I18nValue } from "@/i18n/I18nProvider";
import { translate, type TranslateFn } from "@/i18n/translate";

/** `const t = useT(); t("period.custom")`, same use as getT() on the server. */
export function useT(): TranslateFn {
  const { messages } = useI18n();
  return (key, values) => translate(messages, key, values);
}

/** Language of the page, for the Intl formats of domain/format.ts. */
export function useLocale(): string {
  return useI18n().locale;
}

function useI18n(): I18nValue {
  const value = useContext(I18nContext);
  if (value === null) {
    throw new Error("useT() and useLocale() need an I18nProvider above them (app/layout.tsx).");
  }
  return value;
}
