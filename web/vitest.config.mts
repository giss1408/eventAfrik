import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// The same `@/` alias as tsconfig.json, so tests can render the real pages.
export default defineConfig({
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  oxc: { jsx: { runtime: "automatic" } },
});
