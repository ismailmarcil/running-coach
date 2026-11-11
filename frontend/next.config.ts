import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // For the Docker image (archi.md §17): `next build` also writes .next/standalone, a small
  // server.js with only the node_modules it needs. No effect on `npm run dev`.
  output: "standalone",
  // Next 16 writes agent instructions into AGENTS.md when `next dev` runs under an AI agent;
  // the project keeps its own (CLAUDE.md). false: never written, and an existing block removed.
  agentRules: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
