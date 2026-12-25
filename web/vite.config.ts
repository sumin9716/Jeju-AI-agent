import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

const DEV_API = process.env.VITE_DEV_API ?? 'http://127.0.0.1:8000'

// changeOrigin은 false로 둔다. true면 Host가 바뀌어 서버의 Origin 검사가 로그인 POST를 403으로 거절한다.
const toApi = { target: DEV_API, changeOrigin: false }

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: { '/api': toApi, '/healthz': toApi, '/readyz': toApi },
  },
  build: {
    outDir: 'dist',
    sourcemap: true,
    // 차트 라이브러리는 그것을 쓰는 화면을 열 때만 받도록 덩어리를 나눈다.
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            { name: 'charts', test: /node_modules[\\/](lightweight-charts|fancy-canvas)[\\/]/, priority: 30 },
            {
              name: 'recharts',
              test: /node_modules[\\/](recharts|victory-vendor|d3-[^\\/]+|@reduxjs|redux[^\\/]*|react-redux|immer|reselect|es-toolkit|decimal\.js-light|internmap|eventemitter3)[\\/]/,
              priority: 20,
            },
            { name: 'vendor', test: /node_modules[\\/]/, priority: 10 },
          ],
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    // 스타일은 처리하지 않되 `index.css?raw`(글자 그대로 읽기)는 남긴다. `false`면 그것까지 빈 글자가 되어
    // 색 토큰과 구조 검사가 아무것도 보지 않고 통과한다.
    css: { include: [/[?&]raw\b/] },
    restoreMocks: true,
    unstubGlobals: true,
    // 화면 하나를 끝까지 눌러 보는 테스트는 바쁜 기계에서 기본값 5초를 넘긴다.
    testTimeout: 20_000,
  },
})
