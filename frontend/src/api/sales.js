import request from '@/utils/request/api'

// 分类树：营销后端提供的免登录只读接口（D-20，唯一来源 data/seed/subjects.json）。
// VITE_USE_MOCK=true 时由 mock/sales.js 顶上，接口就绪后直接关闭 mock 即可。
export function getSubjectTree() {
  return request({ url: '/sales/subjects', method: 'get', silent: true })
}
