import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  cacheDir: 'D:/dev-cache/vite',
  server: {
    port: 5173,
  },
});
