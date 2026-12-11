// 学情看板模块路由（组员 4 负责；index.js 已展开 ...analyticsRoutes，勿改 index.js）。
// 顶部导航保持 4 项不动，学情看板从「我的课程」内嵌入口进入（decision：前端入口约定）。
export default [
  {
    path: '/analytics',
    name: 'AnalyticsDashboard',
    component: () => import('@/views/analytics/index.vue'),
    meta: { title: '学情看板', requiresAuth: true }
  }
]
