// 对话页路由：营销 / 答疑两个标签共用一个入口（入口在「我的课程」内嵌）。
export default [
  {
    path: '/chat',
    name: 'Chat',
    component: () => import('@/views/chat/index.vue'),
    meta: { title: 'AI 助手' }
  }
]
