// Core of the translations, shared by getT() (server components) and useT() (client components).

import type en from "./messages/en.json";

/** Every message key, deduced from en.json: a key that does not exist is a compile error. */
export type MessageKey = keyof typeof en;

/** The messages of one language: exactly the keys of en.json, each with its text. */
export type Messages = Record<MessageKey, string>;

/** Text of `key` in the given language's messages. */
export function translate(messages: Messages, key: MessageKey): string {
  return messages[key];
}
