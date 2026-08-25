import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Web 版开发服务器：把 /api 请求代理到本地 Python 引擎服务（默认 8765 端口）
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8765',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
});
