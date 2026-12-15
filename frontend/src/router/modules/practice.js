// 自主练习与章节考试模块路由（组员 1 负责；index.js 已展开 ...practiceRoutes，勿改 index.js）。
// 顶部导航保持 4 项不动，练习/考试页从「我的课程」内嵌入口跳转进入。
export default [
  {
    path: '/practice',
    name: 'PracticeEntry',
    component: () => import('@/views/practice/index.vue'),
    meta: { title: '自主练习', requiresAuth: true }
  },
  {
    path: '/practice/session/:practiceId',
    name: 'PracticeSession',
    component: () => import('@/views/practice/session.vue'),
    meta: { title: '练习作答', requiresAuth: true }
  },
  {
    path: '/practice/result/:practiceId',
    name: 'PracticeResult',
    component: () => import('@/views/practice/result.vue'),
    meta: { title: '练习结果', requiresAuth: true }
  },
  {
    path: '/exam',
    name: 'ExamEntry',
    component: () => import('@/views/exam/index.vue'),
    meta: { title: '章节考试', requiresAuth: true }
  },
  {
    path: '/exam/session/:practiceId',
    name: 'ExamSession',
    component: () => import('@/views/practice/session.vue'),
    meta: { title: '考试作答', requiresAuth: true }
  },
  {
    path: '/exam/result/:practiceId',
    name: 'ExamResult',
    component: () => import('@/views/practice/result.vue'),
    meta: { title: '考试结果', requiresAuth: true }
  },
  {
    path: '/practice/history',
    name: 'PracticeHistory',
    component: () => import('@/views/practice/history.vue'),
    meta: { title: '练习记录', requiresAuth: true }
  },
  {
    path: '/exam/history',
    name: 'ExamHistory',
    component: () => import('@/views/exam/history.vue'),
    meta: { title: '考试记录', requiresAuth: true }
  }
]
