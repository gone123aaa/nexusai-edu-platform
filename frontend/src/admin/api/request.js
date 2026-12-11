import axios from 'axios'
import { ElMessage } from 'element-plus'
import { getAdminToken, removeAdminToken } from '../utils/auth'

// 后台管理端专用 axios 实例：/api/v1/admin 前缀、Bearer JWT、code===0 成功。
// 与前台 api.js（X-Mbz-Token / 40101）分离，避免鉴权与错误码串味。
const adminService = axios.create({
  baseURL: '/api/v1/admin',
  timeout: 30000
})

adminService.interceptors.request.use((config) => {
  const token = getAdminToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

function redirectToLogin() {
  removeAdminToken()
  if (window.location.hash !== '#/login') {
    window.location.hash = '#/login'
  }
}

adminService.interceptors.response.use(
  (response) => {
    if (response.data instanceof Blob) {
      return response.data
    }
    const res = response.data
    if (res && res.code === 0) {
      return res
    }
    const code = res?.code
    if (code === 40100) {
      redirectToLogin()
    } else if (code === 40300 && !response.config?.silent) {
      ElMessage.error('当前角色无权访问该操作')
    }
    const message = res?.message || '请求失败'
    if (!response.config?.silent) {
      ElMessage.error(message)
    }
    return Promise.reject(new Error(message))
  },
  (error) => {
    const status = error.response?.status
    const code = error.response?.data?.code
    if (status === 401 || code === 40100) {
      redirectToLogin()
    }
    const message = error.response?.data?.message || '服务暂时不可用，请稍后重试'
    if (!error.config?.silent) {
      ElMessage.error(message)
    }
    return Promise.reject(new Error(message))
  }
)

export default adminService
