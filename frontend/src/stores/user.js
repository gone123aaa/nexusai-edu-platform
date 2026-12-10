import { defineStore } from 'pinia'
import mbzRequest from '@/utils/request/mbz'
import { getToken, setToken, removeToken } from '@/utils/auth'

// 仅保留 D-27 允许展示的字段，严禁保存 password / openid
function sanitizeUserInfo(raw) {
  if (!raw) return null
  return {
    id: raw.id != null ? String(raw.id) : '',
    nickname: raw.nickname || '',
    avatar: raw.avatar || '',
    isVip: Boolean(raw.isVip),
    mobile: raw.mobile || '',
    loginTimes: raw.loginTimes ?? 0,
    dayStudyTime: raw.dayStudyTime ?? 0,
    weekStudyTime: raw.weekStudyTime ?? 0,
    monthStudyTime: raw.monthStudyTime ?? 0,
    quarterStudyTime: raw.quarterStudyTime ?? 0,
    gmtCreate: raw.gmtCreate || '',
    lastLoginTime: raw.lastLoginTime || '',
    school: raw.school || '',
    sign: raw.sign || '',
    isDisabled: Boolean(raw.isDisabled)
  }
}

export const useUserStore = defineStore('user', {
  state: () => ({
    token: getToken() || '',
    userInfo: null,
    verified: false
  }),
  getters: {
    isLoggedIn: (state) => Boolean(state.token && state.userInfo),
    name: (state) => state.userInfo?.nickname || '',
    avatar: (state) => state.userInfo?.avatar || ''
  },
  actions: {
    async login(payload) {
      const res = await mbzRequest.post('/educenter/member/login', payload)
      const token = res.data?.token || ''
      if (token) {
        setToken(token)
        this.token = token
      }
      await this.fetchUserInfo()
      return res
    },
    async verifyCredentials() {
      await mbzRequest.get('/educenter/member/loginCredentials', { silent: true })
      if (!this.userInfo) {
        await this.fetchUserInfo()
      }
      this.verified = true
    },
    async fetchUserInfo() {
      const res = await mbzRequest.get('/educenter/member/getMemberInfo', { silent: true })
      this.userInfo = sanitizeUserInfo(res.data?.userInfo)
      return this.userInfo
    },
    resetToken() {
      removeToken()
      this.token = ''
      this.userInfo = null
      this.verified = false
    },
    logout() {
      this.resetToken()
    }
  }
})
