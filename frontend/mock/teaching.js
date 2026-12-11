const CONVERSATIONS = [
  {
    conversationId: 'mock-teaching-1',
    title: '为什么需要多头注意力？',
    lastMessage: '多头注意力可以让模型同时关注不同位置和表示子空间。',
    messageCount: 2,
    createdAt: '2026-12-10T12:30:00+00:00',
    updatedAt: '2026-12-10T12:30:04+00:00'
  }
]

const MESSAGES = {
  'mock-teaching-1': [
    {
      messageId: 'mock-teaching-user-1',
      role: 'user',
      message: '为什么需要多头注意力？',
      sources: [],
      createdAt: '2026-12-10T12:30:00+00:00'
    },
    {
      messageId: 'mock-teaching-assistant-1',
      role: 'assistant',
      message: '多头注意力可以让模型同时关注不同位置和不同表示子空间。',
      sources: [
        {
          title: '为什么需要多头注意力',
          snippet: '多个注意力头可以从不同表示子空间关注输入信息。',
          score: 0.87,
          docName: 'transformer.md',
          headingPath: [
            '第五模块：Transformer 热身赛',
            '6. Transformer 训练原理（多头注意力机制）',
            '6.1 为什么需要多头注意力'
          ],
          chunkId: 'mock-chunk-1',
          videoId: '2038619012735361025'
        }
      ],
      createdAt: '2026-12-10T12:30:04+00:00'
    }
  ]
}

const messagesPattern = /^\/api\/v1\/teaching\/conversations\/([^/]+)\/messages$/
const conversationPattern = /^\/api\/v1\/teaching\/conversations\/([^/]+)$/

function pathOnly(config) {
  return (config.url || '').split('?')[0]
}

export default [
  {
    method: 'GET',
    url: '/api/v1/teaching/conversations',
    handler: async () => ({
      code: 0,
      message: 'success',
      data: {
        items: CONVERSATIONS,
        page: 1,
        pageSize: 20,
        total: CONVERSATIONS.length
      }
    })
  },
  {
    method: 'GET',
    url: messagesPattern,
    handler: async (config) => {
      const match = pathOnly(config).match(messagesPattern)
      const conversationId = match?.[1] || ''
      const items = MESSAGES[conversationId] || []
      return {
        code: 0,
        message: 'success',
        data: {
          conversationId,
          items,
          page: 1,
          pageSize: 50,
          total: items.length
        }
      }
    }
  },
  {
    method: 'DELETE',
    url: conversationPattern,
    handler: async (config) => {
      const match = pathOnly(config).match(conversationPattern)
      const conversationId = match?.[1] || ''
      return {
        code: 0,
        message: 'success',
        data: {
          conversationId,
          deletedMessageCount: MESSAGES[conversationId]?.length || 0
        }
      }
    }
  }
]
