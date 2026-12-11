import request from '@/utils/request/api'

export function listTeachingConversations(page = 1, pageSize = 20) {
  return request({
    url: '/teaching/conversations',
    method: 'get',
    params: { page, pageSize },
    silent: true
  })
}

export function getTeachingMessages(conversationId, page = 1, pageSize = 50) {
  return request({
    url: `/teaching/conversations/${conversationId}/messages`,
    method: 'get',
    params: { page, pageSize },
    silent: true
  })
}

export function deleteTeachingConversation(conversationId) {
  return request({
    url: `/teaching/conversations/${conversationId}`,
    method: 'delete',
    silent: true
  })
}
