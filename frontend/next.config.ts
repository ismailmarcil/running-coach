import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // For the Docker image (archi.md §17): `next build` also writes .next/standalone, a small
  // server.js with only the node_modules it needs. No effect on `npm run dev`.
  output: "standalone",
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
