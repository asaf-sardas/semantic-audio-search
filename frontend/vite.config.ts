/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    // Same origin as the app: no CORS needed, and the SSE stream works through the proxy.
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
  test: {
    environment: 'jsdom',
    // Tests use the runner's globals (describe, it, expect, vi) instead of importing 'vitest'.
    // On Windows a lower-case drive letter in the working directory (c:\ vs C:\) makes an
    // import load a second copy of vitest, and every test file then fails to register.
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
  },
})
