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
    >
      <template #extra="{ message }">
        <div
          v-if="message.role === 'assistant' && message.subjectOptions && message.subjectOptions.length > 0"
          class="option-chips"
        >
          <button
            v-for="opt in message.subjectOptions"
            :key="opt.id"
            type="button"
            class="option-chip"
            :disabled="streaming"
            @click="send(opt.title)"
          >
            {{ opt.title }}
          </button>
        </div>

        <div
          v-if="message.role === 'assistant' && message.courses && message.courses.length > 0"
          class="course-cards"
        >
          <article
            v-for="course in message.courses"
            :key="course.courseId"
            class="sales-course-card"
          >
            <div class="course-card-head">
              <strong class="course-card-title">{{ course.title }}</strong>
              <span v-if="course.durationMinutes" class="course-card-meta">
                约 {{ course.durationMinutes }} 分钟
              </span>
            </div>
            <p v-if="course.description" class="course-card-desc">{{ course.description }}</p>
            <router-link class="course-card-link" to="/courses">去课程中心查看 →</router-link>
          </article>
        </div>
      </template>
    </ChatPanel>

    <el-dialog v-model="sourceVisible" :title="activeSource?.title || 'FAQ 来源'" width="520px" append-to-body>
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
    last.courses = Array.isArray(data.courses) ? data.courses : []
    last.subjectOptions = Array.isArray(data.subjectOptions) ? data.subjectOptions : []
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
  messages.value.push({
    id: nextId('user'),
    role: 'user',
    text: normalized,
    sources: [],
    courses: [],
    subjectOptions: []
  })
  messages.value.push({
    id: nextId('assistant'),
    role: 'assistant',
    text: '',
    sources: [],
    courses: [],
    subjectOptions: [],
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
    courses: [],
    subjectOptions: [],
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

.option-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}

.option-chip {
  padding: 5px 12px;
  color: var(--claude-accent);
  font-size: 13px;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 999px;
  cursor: pointer;
}

.option-chip:hover:not(:disabled) {
  border-color: var(--claude-accent);
}

.option-chip:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.course-cards {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 10px;
}

.sales-course-card {
  padding: 12px 14px;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 10px;
}

.course-card-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
}

.course-card-title {
  color: var(--claude-ink);
  font-size: 14px;
}

.course-card-meta {
  flex: none;
  color: var(--claude-muted);
  font-size: 12px;
}

.course-card-desc {
  margin: 6px 0 8px;
  color: var(--claude-muted);
  font-size: 13px;
  line-height: 1.5;
}

.course-card-link {
  color: var(--claude-accent);
  font-size: 12px;
  font-weight: 500;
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
