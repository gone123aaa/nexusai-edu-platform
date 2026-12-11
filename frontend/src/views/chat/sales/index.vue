<template>
  <div class="sales-chat">
    <ChatPanel
      :messages="messages"
      :loading="streaming"
      :error="error"
      placeholder="想了解哪个方向、哪门课，或报名/学习问题，都可以问我"
      empty-text="你好！我是码帮主学院的营销助手，可以帮你选方向、看课程、解答报名与学习问题。"
      @send="send"
      @retry="retry"
      @stop="stop"
      @source-click="showSource"
    />

    <el-dialog v-model="sourceVisible" :title="activeSource?.title || 'FAQ 来源'" width="520px">
      <p class="source-text">{{ activeSource?.snippet }}</p>
      <p v-if="activeSource" class="source-score">相关度 {{ formatScore(activeSource.score) }}</p>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref } from 'vue'

import ChatPanel from '../components/ChatPanel.vue'
import { useChatStream } from '../components/useChatStream'

let sequence = 0
function nextId(prefix) {
  sequence += 1
  return `${prefix}-${sequence}`
}

function createConversationId() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID()
  return `sales-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
}

const conversationId = createConversationId()
const messages = ref([])
const error = ref(null)
const lastQuestion = ref('')
const sourceVisible = ref(false)
const activeSource = ref(null)

const { start, abort, streaming } = useChatStream({
  url: '/api/v1/sales/chat',
  onDelta(text) {
    const last = messages.value.at(-1)
    if (last) last.text += text
  },
  onDone(data) {
    const last = messages.value.at(-1)
    if (!last) return
    last.status = 'done'
    last.sources = data.sources ?? []
    if (data.messageId) last.id = data.messageId
  },
  onError(streamError) {
    const last = messages.value.at(-1)
    if (streamError.kind === 'aborted') {
      if (last) last.status = 'aborted'
      return
    }
    error.value = streamError
    if (last && last.status === 'streaming') last.status = 'error'
  }
})

function send(text) {
  const normalized = text.trim()
  if (!normalized || streaming.value) return
  error.value = null
  lastQuestion.value = normalized
  messages.value.push({ id: nextId('user'), role: 'user', text: normalized, sources: [] })
  messages.value.push({
    id: nextId('assistant'),
    role: 'assistant',
    text: '',
    sources: [],
    status: 'streaming'
  })
  start({ conversationId, message: normalized })
}

function retry() {
  if (!lastQuestion.value || streaming.value) return
  error.value = null
  while (
    messages.value.length > 0 &&
    messages.value.at(-1).role === 'assistant' &&
    messages.value.at(-1).status === 'error'
  ) {
    messages.value.pop()
  }
  messages.value.push({
    id: nextId('assistant'),
    role: 'assistant',
    text: '',
    sources: [],
    status: 'streaming'
  })
  start({ conversationId, message: lastQuestion.value })
}

function stop() {
  abort()
}

function showSource(source) {
  activeSource.value = source
  sourceVisible.value = true
}

function formatScore(score) {
  return typeof score === 'number' && Number.isFinite(score) ? score.toFixed(2) : ''
}
</script>

<style scoped>
.sales-chat {
  height: 100%;
}

.source-text {
  margin: 0;
  color: var(--claude-ink-soft);
  font-size: 14px;
  line-height: 1.7;
  white-space: pre-wrap;
}

.source-score {
  margin: 12px 0 0;
  color: var(--claude-muted);
  font-size: 12px;
}
</style>
