import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// The backend answers only to its own address, so the dev server speaks to it as that address.
const core = 'http://127.0.0.1:8899'
const proxy = { target: core, changeOrigin: true, headers: { origin: core } }

export default defineConfig({
  plugins: [react()],
  server: { host: '127.0.0.1', proxy: { '/api': proxy, '/files': proxy } },
  build: { outDir: 'dist', target: 'es2022' },
  test: { environment: 'jsdom', setupFiles: './src/test/setup.ts', include: ['src/**/*.test.{ts,tsx}'] },
})
