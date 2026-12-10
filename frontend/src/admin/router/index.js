import { createRouter, createWebHashHistory } from 'vue-router'

const adminRoutes = [
  {
    path: '/',
    redirect: '/login'
  },
  {
    path: '/login',
    name: 'AdminLogin',
    component: () => import('@/admin/views/Login.vue'),
    meta: { title: '管理员登录' }
  },
  {
    path: '/dashboard',
    name: 'AdminDashboard',
    component: () => import('@/admin/views/Dashboard.vue'),
    meta: { title: '控制台' }
  }
]

const adminRouter = createRouter({
  history: createWebHashHistory(),
  routes: adminRoutes
})

adminRouter.beforeEach((to) => {
  document.title = (to.meta?.title ? `${to.meta.title} · ` : '') + '码帮智后台管理'
})

export default adminRouter
