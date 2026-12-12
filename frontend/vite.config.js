import { resolve } from 'path'
import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const mbzApiTarget = env.VITE_MBZ_API_TARGET || 'https://www.mbz-edu.cn'
  const backendTarget = env.VITE_BACKEND_TARGET || 'http://localhost:8008'

  return {
    plugins: [vue()],
    resolve: {
      alias: {
        '@': resolve(__dirname, 'src')
      }
    },
    css: {
      preprocessorOptions: {
        scss: {
          api: 'modern-compiler',
          silenceDeprecations: ['import', 'global-builtin', 'color-functions']
        }
      }
    },
    server: {
      port: 5173,
      open: false,
      proxy: {
        '/api': {
          target: backendTarget,
          changeOrigin: true,
          timeout: 180000,
          proxyTimeout: 180000
        },
        '/educenter': {
          target: mbzApiTarget,
          changeOrigin: true,
          secure: true
        },
        '/eduservice': {
          target: mbzApiTarget,
          changeOrigin: true,
          secure: true
        },
        '/eduvod': {
          target: mbzApiTarget,
          changeOrigin: true,
          secure: true
        }
      }
    },
    build: {
      outDir: 'dist',
      assetsDir: 'static',
      rollupOptions: {
        input: {
          main: resolve(__dirname, 'index.html'),
          admin: resolve(__dirname, 'admin.html')
        }
      }
    }
  }
})
