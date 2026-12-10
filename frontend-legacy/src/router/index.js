import Vue from 'vue'
import Router from 'vue-router'

Vue.use(Router)

export const constantRoutes = [
  {
    path: '/',
    name: 'Portal',
    component: () => import('@/views/portal/index'),
    meta: { title: '首页' }
  },
  {
    path: '/courses',
    name: 'Courses',
    component: () => import('@/views/courses/index'),
    meta: { title: '所有课程' }
  },
  {
    path: '/my-courses',
    name: 'MyCourses',
    component: () => import('@/views/my-courses/index'),
    meta: { title: '我的课程', requiresAuth: true }
  },
  {
    path: '/ucenter',
    name: 'Ucenter',
    component: () => import('@/views/ucenter/index'),
    meta: { title: '个人中心', requiresAuth: true }
  },
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/login/index'),
    meta: { title: '登录' }
  },
  {
    path: '/404',
    component: () => import('@/views/404'),
    meta: { title: '页面未找到' }
  },
  { path: '*', redirect: '/404' }
]

export default new Router({
  scrollBehavior: () => ({ y: 0 }),
  routes: constantRoutes
})
