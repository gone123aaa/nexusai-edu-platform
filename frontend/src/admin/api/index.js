import request from './request'

// 登录（公开，无需 token）
export function login(username, password) {
  return request({ url: '/auth/login', method: 'post', data: { username, password }, silent: true })
}

// 当前管理员信息
export function fetchMe() {
  return request({ url: '/auth/me', method: 'get', silent: true })
}

// 课程列表（只读）— price 为数字，不做字符串格式化
export function fetchCourses(params) {
  return request({ url: '/courses', method: 'get', params })
}

// 题目列表 / 详情 / 上下架
export function fetchQuestions(params) {
  return request({ url: '/questions', method: 'get', params })
}

export function fetchQuestionDetail(questionId) {
  return request({ url: `/questions/${questionId}`, method: 'get' })
}

export function updateQuestionStatus(questionId, status) {
  return request({ url: `/questions/${questionId}/status`, method: 'patch', data: { status } })
}

// 线索列表 / 更新跟进状态
export function fetchLeads(params) {
  return request({ url: '/leads', method: 'get', params })
}

export function updateLeadFollow(leadId, followStatus, followNote) {
  return request({
    url: `/leads/${leadId}/follow`,
    method: 'patch',
    data: { followStatus, followNote }
  })
}

// 会话列表 / 详情
export function fetchConversations(params) {
  return request({ url: '/conversations', method: 'get', params })
}

export function fetchConversationDetail(conversationId) {
  return request({ url: `/conversations/${conversationId}`, method: 'get' })
}
