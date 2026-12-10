import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// During development ('npm run dev') the API runs separately (uvicorn, port 8000);
// these paths are forwarded to it so the browser only talks to the Vite server.
const API_URL = 'http://localhost:8000';

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': API_URL,
      '/docs': API_URL,
      '/openapi.json': API_URL,
    },
  },
});
