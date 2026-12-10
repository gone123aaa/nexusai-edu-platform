import router from './router'
import store from './store'
import { getToken } from '@/utils/auth'
import NProgress from 'nprogress'
import 'nprogress/nprogress.css'

router.beforeEach(async(to, from, next) => {
  NProgress.start()
  document.title = (to.meta && to.meta.title ? to.meta.title + ' · ' : '') + '码帮主学院'

  const hasToken = getToken()
  if (to.meta && to.meta.requiresAuth) {
    const loginRoute = { path: '/login', query: { redirect: to.fullPath }}
    if (!hasToken) {
      next(loginRoute)
      NProgress.done()
      return
    }

    try {
      await store.dispatch('user/verifyCredentials')
      next()
    } catch (error) {
      await store.dispatch('user/resetToken')
      next(loginRoute)
    }
    return
  }

  if (hasToken && !store.state.user.userInfo) {
    try {
      await store.dispatch('user/verifyCredentials')
    } catch (error) {
      await store.dispatch('user/resetToken')
    }
  }

  if (to.path === '/login' && getToken() && store.state.user.userInfo) {
    next(to.query.redirect || '/my-courses')
  } else {
    next()
  }
})

router.afterEach(() => NProgress.done())
