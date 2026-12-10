import axios from 'axios'
import { ElMessage } from 'element-plus'
import { getToken, removeToken } from '@/utils/auth'
import { matchMockHandler } from '../../../mock'

const useMock = import.meta.env.VITE_USE_MOCK === 'true'

const apiService = axios.create({
  baseURL: '/api/v1',
  timeout: 30000
})

apiService.interceptors.request.use((config) => {
  const token = getToken()
  if (token) {
    config.headers['X-Mbz-Token'] = token
  }

  if (useMock) {
    const handler = matchMockHandler(config)
    if (handler) {
      config.adapter = async () => {
        const data = await handler(config)
        return {
          data,
          status: 200,
          statusText: 'OK',
          headers: {},
          config
        }
      }
    }
  }

  return config
})

apiService.interceptors.response.use(
  (response) => {
    if (response.status === 204 || response.data === '' || response.data === undefined) {
      return { code: 0, message: 'success', data: null }
    }
    const res = response.data
    if (res && res.code === 0) {
      return res
    }
    if (res && res.code === 40101) {
      removeToken()
      const currentHash = window.location.hash || '#/'
      if (!currentHash.startsWith('#/login')) {
        window.location.hash = `#/login?redirect=${encodeURIComponent(currentHash.slice(1))}`
      }
    }
    const message = (res && res.message) || '请求失败'
    if (!response.config?.silent) {
      ElMessage.error(message)
    }
    return Promise.reject(new Error(message))
  },
  (error) => {
    if (error.response?.status === 401 && error.response?.data?.code === 40101) {
      removeToken()
      const currentHash = window.location.hash || '#/'
      if (!currentHash.startsWith('#/login')) {
        window.location.hash = `#/login?redirect=${encodeURIComponent(currentHash.slice(1))}`
      }
    }
    const message = error.response?.data?.message || '服务暂时不可用，请稍后重试'
    if (!error.config?.silent) {
      ElMessage.error(message)
    }
    return Promise.reject(new Error(message))
  }
)

export default apiService
