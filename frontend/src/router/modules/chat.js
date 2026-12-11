// 智能助教独立路由（从「我的课程」的智能助教按钮进入）。
export default [
  {
    path: '/chat',
    name: 'Chat',
    component: () => import('@/views/chat/index.vue'),
    meta: { title: '智能助教' }
  }
]
