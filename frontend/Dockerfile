# Image of the dashboard (archi.md §17). Two stages: the first builds the app with all the
# dependencies, the second keeps only what runs it (the standalone output of Next).

# ---- Build ----
FROM node:24-slim AS build

# Next sends anonymous usage data by default: never from this app
ENV NEXT_TELEMETRY_DISABLED=1

WORKDIR /app

# Dependencies first, in their own layer: reinstalled only when package*.json change.
# npm ci: installs exactly package-lock.json, from scratch.
COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

# ---- Run ----
FROM node:24-slim

# HOSTNAME: Docker sets it to the container id, and the standalone server listens on it;
# 0.0.0.0 lets the machine reach it through the published port (127.0.0.1:3000 only).
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000

WORKDIR /app

# server.js and its node_modules, then the static files (CSS, JS for the browser), which
# the standalone output leaves out. No public/ folder in this project.
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static

# The node user of the image, not root: the server needs no rights
USER node

EXPOSE 3000
CMD ["node", "server.js"]
