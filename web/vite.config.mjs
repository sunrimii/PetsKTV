import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';

const backend = {
  target: process.env.KTV_BACKEND || 'http://127.0.0.1:8765',
  headers: { host: 'localhost' },
};

export default defineConfig({
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api/': backend,
      '/media/': backend,
    },
  },
  plugins: [vue({
    template: {
      compilerOptions: {
        isCustomElement: tag => tag === 'video-player' || tag.startsWith('media-'),
      },
    },
  })],
});
