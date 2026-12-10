import axios from 'axios'
import { ElMessage } from 'element-plus'
import { getToken, removeToken } from '@/utils/auth'

const mbzService = axios.create({
  baseURL: '',
  timeout: 30000
})

mbzService.interceptors.request.use((config) => {
  const token = getToken()
  if (token) {
    config.headers.token = token
  }
  return config
})

mbzService.interceptors.response.use(
  (response) => {
    const res = response.data
    if (res && (res.success === true || res.code === 20000)) {
      return res
    }
    if (res && res.code === 20081) {
      removeToken()
    }
    const message = (res && res.message) || '外部课程系统请求失败'
    if (!response.config?.silent) {
      ElMessage.error(message)
    }
    return Promise.reject(new Error(message))
  },
  (error) => {
    const message = error.response?.data?.message || '网络连接失败，请稍后重试'
    if (!error.config?.silent) {
      ElMessage.error(message)
    }
    return Promise.reject(new Error(message))
  }
)

export default mbzService
