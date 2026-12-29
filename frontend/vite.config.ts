import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Inside Docker Compose the API is reachable at http://api:8000.
const apiProxyTarget = process.env.VITE_API_PROXY_TARGET ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    // The repo is opened through /mnt/c in WSL; polling makes Vite notice edits there.
    watch: { usePolling: true, interval: 1000 },
    proxy: {
      // The API base is /api/v1, so proxying /api is enough for local dev.
      // Keep the browser's Host header so Django ALLOWED_HOSTS (localhost) accepts
      // the request when the target is the Docker service name http://api:8000.
      '/api': {
        target: apiProxyTarget,
        changeOrigin: false,
      },
      // Product images are served by Django; keep them on the browser's origin
      // when the API is reached through this dev-server proxy.
      '/media': {
        target: apiProxyTarget,
        changeOrigin: false,
      },
    },
  },
})
