// 学情分析 API 封装（docs/contracts/api/analytics.md）。
// 鉴权头 X-Mbz-Token 由 request 拦截器统一注入；studentId 必须是当前登录学员（40300）。
// silent: true 由页面自行渲染错误状态，避免重复弹提示。
import request from '@/utils/request/api'

export function getStudentOverview(studentId) {
  return request({
    url: `/analytics/student/${encodeURIComponent(studentId)}`,
    method: 'get',
    silent: true
  })
}
