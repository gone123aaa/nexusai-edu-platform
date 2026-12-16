import { createRouter, createWebHashHistory } from 'vue-router'
import NProgress from 'nprogress'
import 'nprogress/nprogress.css'

import { getToken } from '@/utils/auth'
import { useUserStore } from '@/stores/user'
import chatRoutes from './modules/chat'
import practiceRoutes from './modules/practice'
import analyticsRoutes from './modules/analytics'

export const constantRoutes = [
  {
    path: '/',
    name: 'Portal',
    component: () => import('@/views/portal/index.vue'),
    meta: { title: '首页' }
  },
  {
    path: '/courses',
    name: 'Courses',
    component: () => import('@/views/courses/index.vue'),
    meta: { title: '所有课程' }
  },
  {
    path: '/my-courses',
    name: 'MyCourses',
    component: () => import('@/views/my-courses/index.vue'),
    meta: { title: '我的课程', requiresAuth: true }
  },
  {
    path: '/learn/:courseId',
    name: 'CourseLearn',
    component: () => import('@/views/learn/index.vue'),
    meta: { title: '课程学习', requiresAuth: true }
  },
  {
    path: '/ucenter',
    name: 'Ucenter',
    component: () => import('@/views/ucenter/index.vue'),
    meta: { title: '个人中心', requiresAuth: true }
  },
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/login/index.vue'),
    meta: { title: '登录' }
  },
  ...chatRoutes,
  ...practiceRoutes,
  ...analyticsRoutes,
  {
    path: '/404',
    name: 'NotFound',
    component: () => import('@/views/404.vue'),
    meta: { title: '页面未找到' }
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/404'
  }
]

const router = createRouter({
  history: createWebHashHistory(),
  scrollBehavior: () => ({ top: 0 }),
  routes: constantRoutes
})

router.beforeEach(async (to, _from, next) => {
  NProgress.start()
  document.title = (to.meta?.title ? `${to.meta.title} · ` : '') + '星枢学院 · NexusAI'

  const userStore = useUserStore()
  const hasToken = getToken()

  if (to.meta?.requiresAuth) {
    const loginRoute = { path: '/login', query: { redirect: to.fullPath } }
    if (!hasToken) {
      next(loginRoute)
      NProgress.done()
      return
    }
    try {
      await userStore.verifyCredentials()
      next()
    } catch {
      userStore.resetToken()
      next(loginRoute)
    }
    return
  }

  if (hasToken && !userStore.userInfo) {
    try {
      await userStore.verifyCredentials()
    } catch {
      userStore.resetToken()
    }
  }

  if (to.path === '/login' && getToken() && userStore.userInfo) {
    next(to.query.redirect || '/my-courses')
  } else {
    next()
  }
})

router.afterEach(() => {
  NProgress.done()
})

export default router
