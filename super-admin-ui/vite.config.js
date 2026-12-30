import path from 'node:path'
import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const __dirname = path.dirname(fileURLToPath(import.meta.url))

export default defineConfig({
  plugins: [react()],
  base: '/assets/netryx/super-admin/',
  build: {
    outDir: path.resolve(__dirname, '../netryx/public/super-admin'),
    emptyOutDir: true,
    manifest: true,
    rollupOptions: {
      input: {
        superAdmin: path.resolve(__dirname, 'src/main.jsx'),
      },
      output: {
        entryFileNames: 'super-admin.js',
        chunkFileNames: 'chunks/[name]-[hash].js',
        assetFileNames: (assetInfo) =>
          assetInfo.name?.endsWith('.css')
            ? 'super-admin.css'
            : 'assets/[name]-[hash][extname]',
      },
    },
  },
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
      '/files': 'http://localhost:8000',
    },
  },
})
