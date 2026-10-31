"use client"; // a React context only exists in the browser part of the tree

// Hands the messages and the locale, read on the server (layout.tsx), to client components.
// They read them with useT() and useLocale() (hooks/useT.ts).

import { createContext, type ReactNode } from "react";

import type { Messages } from "@/i18n/translate";

export type I18nValue = {
  messages: Messages;
  locale: string;
};

/** null outside the provider: useT() then fails loudly instead of showing nothing. */
export const I18nContext = createContext<I18nValue | null>(null);

type I18nProviderProps = I18nValue & {
  children: ReactNode;
};

export function I18nProvider({ messages, locale, children }: I18nProviderProps) {
  return <I18nContext value={{ messages, locale }}>{children}</I18nContext>;
}
