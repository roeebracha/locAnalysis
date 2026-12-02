#!/usr/bin/env bash
# One-time setup on branch ui/shadcn: Tailwind v4 + shadcn/ui (Base UI, nova preset, RTL).
# Run from anywhere: bash scripts/setup_shadcn.sh   (needs network to npm and ui.shadcn.com)
set -euo pipefail
cd "$(dirname "$0")/.."
[ "$(git rev-parse --abbrev-ref HEAD)" = "ui/shadcn" ] || git checkout -b ui/shadcn
cd web

echo "== 1/5 Tailwind v4"
npm install tailwindcss @tailwindcss/vite

echo "== 2/5 CSS entry (old styles kept in a low layer until each screen moves over)"
[ -f src/legacy.css ] || cp src/index.css src/legacy.css
cat > src/index.css <<'CSS'
@layer theme, base, legacy, components, utilities;
@import "tailwindcss";
@import "./legacy.css" layer(legacy);
CSS

echo "== 3/5 Vite plugin + @ alias"
cat > vite.config.ts <<'TS'
import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// base './' so the built app also works as static files (no server); dev proxy to the FastAPI server
export default defineConfig({
  base: './',
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': path.resolve(import.meta.dirname, './src') } },
  server: {
    proxy: { '/api': 'http://localhost:8010', '/work': 'http://localhost:8010' },
  },
})
TS
node -e '
const fs = require("fs");
const root = JSON.parse(fs.readFileSync("tsconfig.json", "utf8"));
root.compilerOptions = { ...(root.compilerOptions || {}), paths: { "@/*": ["./src/*"] } };
fs.writeFileSync("tsconfig.json", JSON.stringify(root, null, 2) + "\n");
let app = fs.readFileSync("tsconfig.app.json", "utf8");
if (!app.includes("\"@/*\"")) app = app.replace("\"compilerOptions\": {", "\"compilerOptions\": {\n    \"paths\": { \"@/*\": [\"./src/*\"] },");
fs.writeFileSync("tsconfig.app.json", app);
'

echo "== 4/5 shadcn init"
npx shadcn@latest init -b base -p nova --rtl -y

echo "== 5/5 shadcn components"
npx shadcn@latest add card badge button tabs table scroll-area separator tooltip progress alert textarea input direction -y

echo
echo "shadcn ready on branch ui/shadcn. Starting the dev server (http://localhost:5173)..."
npm run dev
