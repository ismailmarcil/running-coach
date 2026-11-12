// Core of the translations, shared by getT() (server components) and useT() (client components).

import type en from "./messages/en.json";

/** Every message key, deduced from en.json: a key that does not exist is a compile error. */
export type MessageKey = keyof typeof en;

/** The messages of one language: exactly the keys of en.json, each with its text. */
export type Messages = Record<MessageKey, string>;

/** Values inserted in a text: "Week of {date}" with { date: "Oct 26" }. */
export type MessageValues = Record<string, string>;

/** Signature shared by getT() (server) and useT() (client). */
export type TranslateFn = (key: MessageKey, values?: MessageValues) => string;

/**
 * Text of `key` in the given language's messages, with its {placeholders} filled in.
 * A key without a message (only possible through labelKey) shows the key itself: easier to
 * spot than a blank, as a missing placeholder value.
 */
export function translate(messages: Messages, key: MessageKey, values?: MessageValues): string {
  const text = messages[key] ?? key;
  if (values === undefined) {
    return text;
  }
  // A placeholder without a value stays visible ("{date}"): easier to spot than a blank.
  return text.replace(/\{(\w+)\}/g, (placeholder, name: string) => values[name] ?? placeholder);
}

/**
 * Message key of a run label code: "easy" -> "label.easy" (F10). The catalogue comes from the
 * API and may grow, so its codes are plain strings: this is the one place where a key is not
 * checked at compile time. A code without a message shows "label.<code>".
 */
export function labelKey(code: string): MessageKey {
  return `label.${code}` as MessageKey;
}
