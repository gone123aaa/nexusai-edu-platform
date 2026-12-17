<template>
  <div class="sales-chat">
    <ChatPanel
      :messages="messages"
      :loading="streaming"
      :error="error"
      placeholder="说说你的基础和目标，或直接问一门课…"
      @send="send"
      @retry="retry"
      @stop="stop"
      @source-click="showSource"
    >
      <template #empty="{ prefill, hasDraft }">
        <div class="welcome">
          <AssistantOrb class="welcome-orb" />
          <h2>你想学会做什么？</h2>
          <p>告诉我你的经验和目标，我可以帮你比较方向、找合适的课程。</p>
          <div v-if="!hasDraft" class="starters">
            <button v-for="question in questions" :key="question" type="button" @click="prefill(question)">
              {{ question }}<el-icon><TopRight /></el-icon>
            </button>
          </div>
        </div>
      </template>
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

        <p
          v-if="message.role === 'assistant' && message.leadCaptured"
          class="lead-captured-badge"
        >
          已登记联系方式，老师将尽快联系你
        </p>

        <div v-if="shouldShowLeadCta(message)" class="lead-cta">
          <button
            v-if="activeLeadMessageId !== message.id"
            type="button"
            class="lead-cta-trigger"
            :disabled="streaming"
            @click="openLeadForm(message.id)"
          >
            预约老师 1v1 咨询 / 留联系方式
          </button>

          <form
            v-else
            class="lead-inline-form"
            @submit.prevent="submitLead"
          >
            <div class="lead-type-tabs" role="tablist" aria-label="联系方式类型">
              <button
                type="button"
                class="lead-type-tab"
                :class="{ 'is-active': contactType === 'phone' }"
                @click="switchContactType('phone')"
              >
                手机号
              </button>
              <button
                type="button"
                class="lead-type-tab"
                :class="{ 'is-active': contactType === 'wechat' }"
                @click="switchContactType('wechat')"
              >
                微信号
              </button>
            </div>

            <div class="lead-input-row">
              <input
                v-model="contactValue"
                type="text"
                class="lead-input"
                :inputmode="contactType === 'phone' ? 'tel' : 'text'"
                :placeholder="contactType === 'phone' ? '请输入 11 位手机号' : '请输入微信号（字母开头，6–20 位）'"
                :disabled="streaming"
                @input="contactError = ''"
              >
              <button type="submit" class="lead-submit-btn" :disabled="streaming">
                提交给老师
              </button>
              <button type="button" class="lead-cancel-btn" :disabled="streaming" @click="closeLeadForm">
                取消
              </button>
            </div>

            <p v-if="contactError" class="lead-error" role="alert">{{ contactError }}</p>
          </form>
        </div>
      </template>
    </ChatPanel>

    <el-dialog v-model="sourceVisible" :title="activeSource?.title || 'FAQ 来源'" width="min(520px, 94vw)" append-to-body>
      <p class="source-text">{{ activeSource?.snippet }}</p>
      <p v-if="activeSource" class="source-score">相关度 {{ formatScore(activeSource.score) }}</p>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { TopRight } from '@element-plus/icons-vue'
import AssistantOrb from '@/components/AssistantOrb.vue'

import ChatPanel from '../components/ChatPanel.vue'
import { useChatStream } from '../components/useChatStream'

const PHONE_PATTERN = /^1[3-9]\d{9}$/
const WECHAT_PATTERN = /^[A-Za-z][A-Za-z0-9_-]{5,19}$/
const LEAD_CTA_INTENTS = new Set(['enrollment_faq', 'course_intro', 'lead_capture'])

const questions = [
  '我会 Python，想学大模型应用开发',
  '前端和后端的工作有什么区别？',
  '你们的学习模式和上课形式是什么？'
]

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
const leadCaptured = ref(false)
const activeLeadMessageId = ref(null)
const contactType = ref('phone')
const contactValue = ref('')
const contactError = ref('')

const userMessageCount = computed(
  () => messages.value.filter(item => item.role === 'user').length
)

const latestAssistantId = computed(() => {
  for (let i = messages.value.length - 1; i >= 0; i -= 1) {
    if (messages.value[i].role === 'assistant') return messages.value[i].id
  }
  return null
})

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
    last.intent = data.intent || ''
    last.leadCaptured = Boolean(data.leadCaptured)
    last.sources = data.sources ?? []
    last.courses = Array.isArray(data.courses) ? data.courses : []
    last.subjectOptions = Array.isArray(data.subjectOptions) ? data.subjectOptions : []
    if (data.messageId) last.id = data.messageId
    if (last.leadCaptured) {
      leadCaptured.value = true
      closeLeadForm()
    }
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
  closeLeadForm()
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
    intent: '',
    leadCaptured: false,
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
    intent: '',
    leadCaptured: false,
    sources: [],
    courses: [],
    subjectOptions: [],
    status: 'streaming'
  })
  start({ conversationId, message: lastQuestion.value })
}

function shouldShowLeadCta(message) {
  if (leadCaptured.value || streaming.value) return false
  if (message.role !== 'assistant' || message.status !== 'done') return false
  if (message.id !== latestAssistantId.value) return false
  if (LEAD_CTA_INTENTS.has(message.intent)) return true
  if (message.intent === 'study_faq') {
    return userMessageCount.value >= 2 || !message.sources || message.sources.length === 0
  }
  return false
}

function openLeadForm(messageId) {
  activeLeadMessageId.value = messageId
  contactError.value = ''
}

function closeLeadForm() {
  activeLeadMessageId.value = null
  contactValue.value = ''
  contactError.value = ''
}

function switchContactType(type) {
  contactType.value = type
  contactValue.value = ''
  contactError.value = ''
}

function submitLead() {
  const value = contactValue.value.trim()
  if (contactType.value === 'phone') {
    if (!PHONE_PATTERN.test(value)) {
      contactError.value = '请输入 11 位中国大陆手机号'
      return
    }
    send(`我的手机号是 ${value}，请安排老师联系我`)
    return
  }
  if (!WECHAT_PATTERN.test(value)) {
    contactError.value = '微信号需以字母开头，6–20 位字母、数字、下划线或短横线'
    return
  }
  send(`我的微信号是 ${value}，请安排老师联系我`)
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

.welcome {
  margin: auto;
  padding: 10px 0;
  text-align: center;
  color: var(--claude-ink);
}
.welcome-orb { font-size: 56px; }
.welcome h2 { margin: 18px 0 8px; font-size: clamp(21px, 2.3vw, 28px); }
.welcome p { margin: 0 auto; max-width: 32em; line-height: 1.7; font-size: 14px; color: var(--claude-muted); }
.starters { display: grid; gap: 8px; max-width: 340px; margin: 22px auto 0; }
.starters button {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 12px 15px;
  min-height: 44px;
  text-align: left;
  border: 1px solid var(--claude-border);
  border-radius: 13px;
  background: var(--claude-card);
  color: var(--claude-ink-soft);
  font-size: 14px;
  cursor: pointer;
  transition: border-color .2s, background-color .2s;
}
.starters button:hover { border-color: #a6b9f7; background: #f5f8ff; }
.starters .el-icon { color: #4563bb; }
@media (max-height: 760px) {
  .welcome { padding-block: 4px; }
  .welcome-orb { font-size: 44px; }
  .welcome h2 { margin: 10px 0 4px; font-size: 22px; }
  .starters { margin-top: 14px; }
}
@media (max-height: 650px) {
  .welcome-orb { display: none; }
  .welcome h2 { margin-top: 0; }
  .starters { margin-top: 12px; gap: 6px; }
}

@media (min-width: 540px) and (max-height: 450px) {
  .welcome { padding: 0; }
  .welcome h2 { font-size: 18px; }
  .welcome p { font-size: 13px; }
  .starters { grid-template-columns: repeat(3, 1fr); max-width: 790px; }
  .starters button { padding: 8px 10px; gap: 4px; font-size: 13px; line-height: 1.5; }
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

.lead-captured-badge {
  display: inline-flex;
  align-items: center;
  margin: 10px 0 0;
  padding: 4px 10px;
  color: var(--claude-accent-ink);
  font-size: 12px;
  font-weight: 500;
  background: var(--claude-accent-soft);
  border: 1px solid rgb(30 90 99 / 22%);
  border-radius: 999px;
}

.lead-cta {
  margin-top: 10px;
}

.lead-cta-trigger {
  padding: 6px 14px;
  color: var(--claude-accent-ink);
  font-size: 13px;
  font-weight: 500;
  background: var(--claude-accent-soft);
  border: 1px solid rgb(30 90 99 / 28%);
  border-radius: 999px;
  cursor: pointer;
  transition: background-color 0.18s ease, border-color 0.18s ease;
}

.lead-cta-trigger:hover:not(:disabled) {
  background: #e1eff1;
  border-color: var(--claude-accent);
}

.lead-cta-trigger:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.lead-inline-form {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 12px;
}

.lead-type-tabs {
  display: inline-flex;
  gap: 6px;
}

.lead-type-tab {
  padding: 4px 10px;
  color: var(--claude-muted);
  font-size: 12px;
  background: var(--claude-surface);
  border: 1px solid var(--claude-border);
  border-radius: 999px;
  cursor: pointer;
}

.lead-type-tab.is-active {
  color: var(--claude-accent-ink);
  font-weight: 600;
  background: var(--claude-accent-soft);
  border-color: var(--claude-accent);
}

.lead-input-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.lead-input {
  flex: 1 1 180px;
  min-width: 0;
  height: 34px;
  padding: 0 10px;
  color: var(--claude-ink);
  font-size: 13px;
  background: var(--claude-surface);
  border: 1px solid var(--claude-control-border);
  border-radius: 8px;
}

.lead-input:focus {
  outline: none;
  background: var(--claude-card);
  border-color: var(--claude-accent);
}

.lead-submit-btn {
  height: 34px;
  padding: 0 14px;
  color: #ffffff;
  font-size: 12px;
  font-weight: 500;
  background: var(--claude-accent);
  border: none;
  border-radius: 8px;
  cursor: pointer;
}

.lead-submit-btn:hover:not(:disabled) {
  background: var(--claude-accent-hover);
}

.lead-cancel-btn {
  height: 34px;
  padding: 0 10px;
  color: var(--claude-muted);
  font-size: 12px;
  background: transparent;
  border: 1px solid var(--claude-border);
  border-radius: 8px;
  cursor: pointer;
}

.lead-cancel-btn:hover:not(:disabled) {
  color: var(--claude-ink);
  border-color: var(--claude-border-hover);
}

.lead-error {
  margin: 0;
  color: #c43c3c;
  font-size: 12px;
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
