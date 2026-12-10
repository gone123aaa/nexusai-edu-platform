import axios from 'axios'
import { Message } from 'element-ui'
import { getToken } from '@/utils/auth'

const service = axios.create({
  baseURL: process.env.VUE_APP_BASE_API || '',
  timeout: 30000
})

service.interceptors.request.use(config => {
  const token = getToken()
  if (token) {
    config.headers.token = token
  }
  return config
})

service.interceptors.response.use(response => {
  const res = response.data
  if (res && (res.success === true || res.code === 20000)) {
    return res
  }

  const message = (res && res.message) || '请求失败'
  if (!response.config || !response.config.silent) {
    Message.error(message)
  }
  return Promise.reject(new Error(message))
}, error => {
  const message = (error.response && error.response.data && error.response.data.message) || '网络连接失败，请稍后重试'
  if (!error.config || !error.config.silent) {
    Message.error(message)
  }
  return Promise.reject(new Error(message))
})

export default service
