import { createRouter, createWebHashHistory } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAdminStore } from '../stores/admin'
import { getAdminToken } from '../utils/auth'

const adminRoutes = [
  { path: '/', redirect: '/login' },
  {
    path: '/login',
    name: 'AdminLogin',
    component: () => import('../views/Login.vue'),
    meta: { title: '管理员登录' }
  },
  {
    path: '/dashboard',
    component: () => import('../views/Dashboard.vue'),
    // 重定向到 profile 由守卫兜底：守卫先 fetchMe 再放行，避免此时 role/menus 尚未就绪。
    redirect: { name: 'AdminProfile' },
    meta: { title: '控制台', requiresAuth: true },
    children: [
      {
        path: 'courses',
        name: 'courses',
        component: () => import('../views/Courses.vue'),
        meta: { title: '课程管理', module: 'courses' }
      },
      {
        path: 'questions',
        name: 'questions',
        component: () => import('../views/Questions.vue'),
        meta: { title: '题目管理', module: 'questions' }
      },
      {
        path: 'leads',
        name: 'leads',
        component: () => import('../views/Leads.vue'),
        meta: { title: '线索管理', module: 'leads' }
      },
      {
        path: 'conversations',
        name: 'conversations',
        component: () => import('../views/Conversations.vue'),
        meta: { title: '会话管理', module: 'conversations' }
      },
      {
        path: 'analytics',
        name: 'analytics',
        component: () => import('../views/Analytics.vue'),
        meta: { title: '学情看板', module: 'analytics' }
      },
      {
        path: 'settings',
        name: 'settings',
        component: () => import('../views/Settings.vue'),
        meta: { title: '系统配置', module: 'settings' }
      },
      {
        path: 'monitor',
        name: 'monitor',
        component: () => import('../views/Monitor.vue'),
        meta: { title: '系统监控', module: 'monitor' }
      },
      {
        path: 'documents',
        name: 'documents',
        component: () => import('../views/Documents.vue'),
        meta: { title: '知识库导入' }
      },
      {
        path: 'danmaku',
        name: 'danmaku',
        component: () => import('../views/Danmaku.vue'),
        meta: { title: '弹幕管理', module: 'courses' }
      },
      {
        path: 'profile',
        name: 'AdminProfile',
        component: () => import('../views/Profile.vue'),
        meta: { title: '账号信息' }
      }
    ]
  },
  { path: '/:pathMatch(.*)*', redirect: '/dashboard' }
]

const adminRouter = createRouter({
  history: createWebHashHistory(),
  routes: adminRoutes
})

adminRouter.beforeEach(async (to) => {
  document.title = (to.meta?.title ? `${to.meta.title} · ` : '') + '码帮智后台管理'

  const store = useAdminStore()
  const hasToken = getAdminToken()

  if (to.meta?.requiresAuth) {
    if (!hasToken) {
      return { name: 'AdminLogin', query: { redirect: to.fullPath } }
    }
    if (!store.user) {
      try {
        await store.fetchMe()
      } catch {
        store.reset()
        return { name: 'AdminLogin', query: { redirect: to.fullPath } }
      }
    }
    const moduleKey = to.meta?.module
    if (moduleKey && !store.can(moduleKey)) {
      ElMessage.warning('当前角色无权访问该模块')
      return { name: 'AdminProfile' }
    }
    return true
  }

  if (to.name === 'AdminLogin' && hasToken && store.user) {
    return { name: 'AdminProfile' }
  }
  return true
})

export default adminRouter
