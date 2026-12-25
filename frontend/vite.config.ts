import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config.js';

// base is "/" because nginx serves the SPA at the root. In development, /api is proxied to the
// API on port 8042 with the /api prefix removed, mirroring the nginx location in nginx.conf.
export default defineConfig({
  base: '/',
  plugins: [react()],
  server: {
    port: 3042,
    proxy: {
      '/api': {
        target: 'http://localhost:8042',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./tests/setup.ts'],
    include: ['tests/**/*.test.{ts,tsx}'],
    css: false,
  },
});
