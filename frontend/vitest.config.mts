import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: {
    // Same alias as tsconfig.json: `@/i18n/translate` -> src/i18n/translate.ts
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  test: {
    include: ["src/**/*.test.ts"], // test files sit next to the file they test
    environment: "node", // pure functions only: no browser needed
  },
});
