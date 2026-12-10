// 轻量零依赖 Mock 注册中心（方案 A）
// 各模块在 mock/<模块>.js 导出默认数组：[{ method, url, handler }]
const modules = import.meta.glob('./*.js', { eager: true })

const routes = []
for (const [path, mod] of Object.entries(modules)) {
  if (path === './index.js') continue
  if (Array.isArray(mod.default)) {
    routes.push(...mod.default)
  }
}

export function matchMockHandler(config) {
  const method = (config.method || 'get').toUpperCase()
  const rawUrl = config.url || ''
  const fullPath = rawUrl.startsWith('/api/v1') ? rawUrl : `/api/v1${rawUrl.startsWith('/') ? '' : '/'}${rawUrl}`
  const pathOnly = fullPath.split('?')[0]

  for (const route of routes) {
    if ((route.method || 'GET').toUpperCase() !== method) continue
    if (typeof route.url === 'string' && route.url === pathOnly) {
      return route.handler
    }
    if (route.url instanceof RegExp && route.url.test(pathOnly)) {
      return route.handler
    }
  }
  return null
}
