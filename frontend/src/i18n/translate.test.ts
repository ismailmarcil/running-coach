import { describe, expect, it } from "vitest";

import en from "@/i18n/messages/en.json";
import { translate, type Messages } from "@/i18n/translate";

describe("translate", () => {
  it("returns the text of the key in the given messages", () => {
    expect(translate(en, "app.name")).toBe("Running coach");
  });

  it("uses the messages it receives, whatever the language", () => {
    // Every key is required (Messages): start from English, change the one under test.
    const french: Messages = { ...en, "app.name": "Coach de course" };

    expect(translate(french, "app.name")).toBe("Coach de course");
  });

  it("fills in the {placeholders} of a text", () => {
    const messages: Messages = { ...en, "app.name": "Week of {date}" };

    expect(translate(messages, "app.name", { date: "Oct 26" })).toBe("Week of Oct 26");
  });

  it("leaves a placeholder visible when its value is missing", () => {
    const messages: Messages = { ...en, "app.name": "Week of {date}" };

    expect(translate(messages, "app.name", {})).toBe("Week of {date}");
  });
});
