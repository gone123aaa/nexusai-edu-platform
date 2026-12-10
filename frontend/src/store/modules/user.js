import { login, checkLoginCredentials, getMemberInfo } from '@/api/mbz'
import { getToken, setToken, removeToken } from '@/utils/auth'

const initialState = () => ({ token: getToken() || '', userInfo: null, verified: false })

export default {
  namespaced: true,
  state: initialState(),
  mutations: {
    SET_TOKEN(state, token) {
      state.token = token
    },
    SET_USER_INFO(state, userInfo) {
      state.userInfo = userInfo
    },
    SET_VERIFIED(state, verified) {
      state.verified = verified
    },
    RESET_STATE(state) {
      Object.assign(state, initialState())
    }
  },
  actions: {
    async login({ commit, dispatch }, form) {
      const res = await login(form)
      const token = res.data && res.data.token
      if (!token) {
        throw new Error('获取登录凭证失败')
      }

      setToken(token)
      commit('SET_TOKEN', token)
      commit('SET_VERIFIED', true)
      await dispatch('getInfo')
    },
    async verifyCredentials({ commit, dispatch, state }, { force = false } = {}) {
      await checkLoginCredentials(true)
      commit('SET_VERIFIED', true)
      if (!state.userInfo || force) {
        await dispatch('getInfo', true)
      }
      return state.userInfo
    },
    async getInfo({ commit }, silent = false) {
      const res = await getMemberInfo(silent)
      const userInfo = res.data && res.data.userInfo ? res.data.userInfo : null
      if (!userInfo) {
        throw new Error('获取用户信息失败')
      }

      commit('SET_USER_INFO', userInfo)
      return userInfo
    },
    logout({ dispatch }) {
      return dispatch('resetToken')
    },
    resetToken({ commit }) {
      removeToken()
      commit('RESET_STATE')
    }
  }
}
