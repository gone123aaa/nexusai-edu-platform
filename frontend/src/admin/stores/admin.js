import { defineStore } from 'pinia'
import * as api from '../api'
import { getAdminToken, setAdminToken, removeAdminToken } from '../utils/auth'

// 模块 -> 角色可见性（与 admin.md FR-025 角色矩阵一致；后端仍有 require_roles 兜底）
export const MODULES = [
  { key: 'courses', title: '课程管理', roles: ['admin', 'teacher'] },
  { key: 'questions', title: '题目管理', roles: ['admin', 'teacher'] },
  { key: 'leads', title: '线索管理', roles: ['admin', 'sales'] },
  { key: 'conversations', title: '会话管理', roles: ['admin', 'teacher', 'sales'] },
  { key: 'analytics', title: '学情看板', roles: ['admin', 'teacher'] },
  { key: 'settings', title: '系统配置', roles: ['admin'] },
  { key: 'monitor', title: '系统监控', roles: ['admin'] }
]

export const useAdminStore = defineStore('admin', {
  state: () => ({
    token: getAdminToken() || '',
    user: null
  }),
  getters: {
    isLoggedIn: (state) => Boolean(state.token && state.user),
    role: (state) => state.user?.role || '',
    username: (state) => state.user?.username || '',
    // 菜单以后端下发为准，未取到时用角色矩阵兜底
    menus: (state) => {
      const granted = state.user?.menus
      if (Array.isArray(granted) && granted.length) return granted
      return MODULES.filter((m) => m.roles.includes(state.user?.role)).map((m) => m.key)
    },
    can: (state) => (moduleKey) => state.user?.menus
      ? state.user.menus.includes(moduleKey)
      : MODULES.some((m) => m.key === moduleKey && m.roles.includes(state.user?.role))
  },
  actions: {
    async login(username, password) {
      const res = await api.login(username, password)
      const { token, user } = res.data || {}
      if (token) {
        setAdminToken(token)
        this.token = token
      }
      this.user = user || null
      return this.user
    },
    async fetchMe() {
      const res = await api.fetchMe()
      this.user = res.data || null
      return this.user
    },
    reset() {
      removeAdminToken()
      this.token = ''
      this.user = null
    },
    async logout() {
      this.reset()
    }
  }
})
