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

// 知识库文档导入（支持 PDF / Markdown，可选 teaching / sales 目标库）
export function fetchDocuments(params) {
  return request({ url: '/documents', method: 'get', params })
}

export function uploadDocument(file, target) {
  return request({
    url: '/documents',
    method: 'post',
    params: { target },
    data: file,
    headers: {
      'Content-Type': file.type || 'application/octet-stream',
      'X-Document-Name': encodeURIComponent(file.name)
    },
    timeout: 120000
  })
}

export function fetchDocumentDetail(jobId) {
  return request({ url: `/documents/${jobId}`, method: 'get' })
}

export function fetchDocumentPdfPage(jobId, page) {
  return request({
    url: `/documents/${jobId}/pdf/pages/${page}`,
    method: 'get',
    responseType: 'blob',
    timeout: 30000
  })
}

export function updateDocumentDraft(jobId, markdown, revision) {
  return request({
    url: `/documents/${jobId}/draft`,
    method: 'put',
    data: { markdown, revision }
  })
}

export function publishDocument(jobId, revision, confirmed) {
  return request({
    url: `/documents/${jobId}/publish`,
    method: 'post',
    data: { revision, confirmed },
    timeout: 180000
  })
}

export function deleteDocument(jobId) {
  return request({ url: `/documents/${jobId}`, method: 'delete' })
}

export function fetchDanmakuList(params) {
  return request({ url: '/danmaku', method: 'get', params })
}

export function deleteDanmaku(danmakuId) {
  return request({ url: `/danmaku/${encodeURIComponent(danmakuId)}`, method: 'delete' })
}

// 学情看板（FR-033，只读）
export function fetchAnalyticsStudents() {
  return request({ url: '/analytics/students', method: 'get' })
}

export function fetchAnalyticsStudent(studentId) {
  return request({ url: `/analytics/students/${encodeURIComponent(studentId)}`, method: 'get' })
}

export function fetchPracticeSessions(params) {
  return request({ url: '/analytics/practice-sessions', method: 'get', params })
}

export function fetchPracticeAnswers(practiceId) {
  return request({ url: `/analytics/practice-sessions/${encodeURIComponent(practiceId)}/answers`, method: 'get' })
}

// 系统配置（FR-034，仅 admin）
export function fetchConfig() {
  return request({ url: '/config', method: 'get' })
}

export function updateConfig(values) {
  return request({ url: '/config', method: 'put', data: { values } })
}

// 系统监控（FR-035）
export function fetchMonitorHealth() {
  return request({ url: '/monitor/health', method: 'get' })
}

export function fetchMonitorTokenUsage(params) {
  return request({ url: '/monitor/token-usage', method: 'get', params })
}

export function fetchMonitorTasks(params) {
  return request({ url: '/monitor/tasks', method: 'get', params })
}

export function fetchMonitorTaskLogs(taskId) {
  return request({ url: `/monitor/tasks/${encodeURIComponent(taskId)}/logs`, method: 'get' })
}
