import react from '@vitejs/plugin-react'
import { copyFileSync } from 'node:fs'
import { defineConfig } from 'vite'

/** The public demo on GitHub Pages: the app on saved answers. It has no service worker and no sign-in. */
export default defineConfig({
  root: import.meta.dirname,
  base: '/food-coach-ai/',
  define: { 'import.meta.env.VITE_API_URL': '"/api"' },
  build: { outDir: '../dist-demo', emptyOutDir: true },
  plugins: [react(), {
    // GitHub Pages shows 404.html for an address it has no file for, so reloading a page of the app works.
    name: 'pages-404',
    writeBundle: ({ dir }) => copyFileSync(`${dir}/index.html`, `${dir}/404.html`),
  }],
})
