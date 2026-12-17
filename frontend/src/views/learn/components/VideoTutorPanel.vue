<template>
  <section class="tutor-panel" aria-label="智能助教边看边问">
    <div class="tutor-toolbar">
      <div class="scope-switch" role="group" aria-label="答疑范围">
        <button
          type="button"
          class="scope-pill"
          :class="{ 'is-active': scope === 'video' }"
          :disabled="!video"
          @click="scope = 'video'"
        >
          仅问本节
        </button>
        <button
          type="button"
          class="scope-pill"
          :class="{ 'is-active': scope === 'all' }"
          @click="scope = 'all'"
        >
          问全课
        </button>
      </div>
      <div class="toolbar-actions">
        <el-tooltip content="新建会话" placement="top">
          <button
            type="button"
            class="icon-btn"
            aria-label="新建会话"
            @click="newConversation"
          >
            <el-icon><Plus /></el-icon>
          </button>
        </el-tooltip>
        <el-tooltip content="全屏模式打开" placement="top">
          <button
            type="button"
            class="icon-btn"
            aria-label="全屏模式打开"
            @click="openFullscreen"
          >
            <el-icon><FullScreen /></el-icon>
          </button>
        </el-tooltip>
      </div>
    </div>

    <div v-if="scope === 'video' && video" class="video-context-bar" :title="video.title">
      <span class="ctx-dot" aria-hidden="true" />
      <span class="ctx-label">本节：第 {{ video._index || 1 }} 节 · {{ video.title }}</span>
    </div>

    <ChatPanel
      class="tutor-chat-panel"
      :messages="messages"
      :loading="streaming"
      :error="error"
      :placeholder="inputPlaceholder"
      :show-sources="true"
      empty-text="针对当前视频内容随时提问"
      @send="send"
      @retry="retry"
      @stop="abort"
      @source-click="openSource"
    >
      <template #empty>
        <div class="tutor-empty">
          <p class="empty-title">
            {{ scope === 'video' && video ? '针对当前视频边看边问' : '针对全部课程课件提问' }}
          </p>
          <p class="empty-sub">
            {{
              scope === 'video' && video
                ? `助教已聚焦《${video.title}》的讲解内容`
                : '助教将在课程全部课件中检索并附带溯源'
            }}
          </p>
          <div class="quick-prompts">
            <button
              v-for="prompt in quickPrompts"
              :key="prompt"
              type="button"
              class="quick-chip"
              :disabled="streaming"
              @click="send(prompt)"
            >
              {{ prompt }}
            </button>
          </div>
        </div>
      </template>
    </ChatPanel>

    <el-drawer v-model="sourceVisible" title="参考来源" size="min(460px, 92vw)">
      <template v-if="selectedSource">
        <div class="source-detail">
          <span class="source-score">相关度 {{ formatScore(selectedSource.score) }}</span>
          <h3>{{ selectedSource.title }}</h3>
          <p class="source-snippet">{{ selectedSource.snippet }}</p>
          <dl>
            <div>
              <dt>来源</dt>
              <dd>{{ selectedSource.docName || '-' }}</dd>
            </div>
            <div v-if="selectedSource.pageLabel">
              <dt>页码</dt>
              <dd>{{ selectedSource.pageLabel }}</dd>
            </div>
            <div>
              <dt>章节</dt>
              <dd>{{ formatHeadingPath(selectedSource.headingPath) }}</dd>
            </div>
          </dl>
        </div>
      </template>
    </el-drawer>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import { FullScreen, Plus } from '@element-plus/icons-vue'

import { getToken, removeToken } from '@/utils/auth'
import ChatPanel from '@/views/chat/components/ChatPanel.vue'
import { useChatStream } from '@/views/chat/components/useChatStream.js'

const props = defineProps({
  courseId: { type: String, required: true },
  video: { type: Object, default: null }
})

const router = useRouter()

const scope = ref('video')
const conversationId = ref(createConversationId())
const messages = ref([])
const error = ref(null)
const lastQuestion = ref('')
const sourceVisible = ref(false)
const selectedSource = ref(null)

const quickPrompts = computed(() =>
  scope.value === 'video' && props.video
    ? ['总结本节视频的核心知识点', '把本节最关键的概念举例讲清楚', '本节有哪些容易混淆的细节？']
    : ['梳理这门课的核心知识框架', '帮我对比一下本课的关键概念']
)

const inputPlaceholder = computed(() =>
  scope.value === 'video' && props.video
    ? '针对当前视频内容提问…'
    : '请输入课程问题…'
)

const { start, abort, streaming } = useChatStream({
  url: '/api/v1/teaching/ask',
  headers: () => ({ 'X-Mbz-Token': getToken() || '' }),
  onDelta(text) {
    const assistant = findActiveAssistant()
    if (assistant) assistant.text += text
  },
  onDone(data) {
    const assistant = findActiveAssistant()
    if (!assistant) return
    if (data?.messageId) assistant.id = data.messageId
    assistant.sources = Array.isArray(data?.sources) ? data.sources : []
    assistant.status = 'done'
  },
  onError(streamError) {
    if (streamError?.code === 40101) {
      removeToken()
      router.push({ path: '/login', query: { redirect: router.currentRoute.value.fullPath } })
      return
    }
    const assistant = findActiveAssistant()
    if (streamError?.kind === 'aborted') {
      if (assistant) assistant.status = 'aborted'
      error.value = null
      return
    }
    if (assistant) assistant.status = 'error'
    error.value = {
      ...streamError,
      message: streamError?.message || '回答未完成，请稍后重试'
    }
  }
})

function newConversation() {
  if (streaming.value) abort()
  conversationId.value = createConversationId()
  messages.value = []
  error.value = null
  lastQuestion.value = ''
}

function openFullscreen() {
  const query = { tab: 'teaching' }
  if (messages.value.length > 0 && conversationId.value) {
    query.conversationId = conversationId.value
  }
  router.push({ path: '/chat', query })
}

async function send(text) {
  const question = String(text || '').trim()
  if (!question || streaming.value) return
  if (!conversationId.value) conversationId.value = createConversationId()
  await runQuestion(question, true)
}

async function retry() {
  if (!lastQuestion.value || streaming.value) return
  const lastAssistantIndex = findLastIndex(messages.value, (item) => item.role === 'assistant')
  if (lastAssistantIndex >= 0 && messages.value[lastAssistantIndex].status === 'error') {
    messages.value.splice(lastAssistantIndex, 1)
  }
  error.value = null
  await runQuestion(lastQuestion.value, false)
}

async function runQuestion(question, appendUser) {
  error.value = null
  lastQuestion.value = question
  if (appendUser) {
    messages.value.push({
      id: createMessageId('user'),
      role: 'user',
      text: question,
      sources: [],
      status: 'done'
    })
  }
  messages.value.push({
    id: createMessageId('assistant'),
    role: 'assistant',
    text: '',
    sources: [],
    status: 'streaming'
  })

  const payload = {
    conversationId: conversationId.value,
    question,
    scope: scope.value === 'video' && props.video ? 'video' : 'all'
  }
  if (payload.scope === 'video' && props.video) {
    payload.courseId = String(props.courseId)
    payload.videoId = String(props.video.id)
    if (props.video.title) payload.videoTitle = String(props.video.title)
  }

  try {
    await start(payload)
  } catch (startError) {
    const assistant = findActiveAssistant()
    if (assistant) assistant.status = 'error'
    error.value = {
      kind: startError?.kind || 'network',
      message: startError?.message || '请求未能完成'
    }
  }
}

function findActiveAssistant() {
  const index = findLastIndex(messages.value, (item) => item.role === 'assistant')
  return index >= 0 ? messages.value[index] : null
}

function openSource(source) {
  selectedSource.value = source || null
  sourceVisible.value = true
}

function createConversationId() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID()
  return `teaching-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
}

function createMessageId(role) {
  return `${role}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

function findLastIndex(items, predicate) {
  for (let index = items.length - 1; index >= 0; index -= 1) {
    if (predicate(items[index])) return index
  }
  return -1
}

function formatScore(score) {
  const value = Number(score)
  return Number.isFinite(value) ? `${Math.round(value * 100)}%` : '-'
}

function formatHeadingPath(path) {
  return Array.isArray(path) ? path.join(' > ') : path || '-'
}

onBeforeUnmount(() => abort())
</script>

<style scoped>
.tutor-panel {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  background: var(--claude-card);
}

.tutor-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--claude-border);
  background: var(--claude-surface);
  flex-shrink: 0;
}

.scope-switch {
  display: inline-flex;
  padding: 2px;
  border-radius: 8px;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  gap: 2px;
}

.scope-pill {
  border: none;
  background: transparent;
  color: var(--claude-muted);
  font-size: 12px;
  padding: 4px 9px;
  border-radius: 6px;
  cursor: pointer;
  transition: background-color 0.15s ease, color 0.15s ease;
}

.scope-pill.is-active {
  background: #2563eb;
  color: #ffffff;
  font-weight: 500;
}

.scope-pill:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.toolbar-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.icon-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border-radius: 6px;
  border: 1px solid var(--claude-border);
  background: var(--claude-card);
  color: var(--claude-ink);
  cursor: pointer;
  transition: border-color 0.15s ease, color 0.15s ease, background-color 0.15s ease;
}

.icon-btn:hover {
  border-color: #2563eb;
  color: #2563eb;
  background: #eff6ff;
}

.video-context-bar {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  background: #f8fafc;
  border-bottom: 1px solid var(--claude-border);
  font-size: 12px;
  color: var(--claude-muted);
  flex-shrink: 0;
}

.ctx-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #2563eb;
  flex-shrink: 0;
}

.ctx-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tutor-chat-panel {
  flex: 1;
  min-height: 0;
}

.tutor-panel :deep(.chat-panel) {
  border: none;
  border-radius: 0;
  min-height: 0;
  height: 100%;
}

.tutor-panel :deep(.chat-list) {
  padding: 12px;
}

.tutor-panel :deep(.composer) {
  padding: 8px 10px 10px;
}

.tutor-panel :deep(.composer-inner) {
  padding: 8px 10px;
}

.tutor-empty {
  padding: 20px 8px;
  text-align: center;
}

.empty-title {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: var(--claude-ink);
}

.empty-sub {
  margin: 6px 0 14px;
  font-size: 12px;
  color: var(--claude-muted);
  line-height: 1.5;
}

.quick-prompts {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.quick-chip {
  width: 100%;
  padding: 8px 10px;
  text-align: left;
  font-size: 12.5px;
  color: var(--claude-ink);
  background: var(--claude-surface);
  border: 1px solid var(--claude-border);
  border-radius: 8px;
  cursor: pointer;
  transition: border-color 0.15s ease, background-color 0.15s ease, color 0.15s ease;
}

.quick-chip:hover:not(:disabled) {
  border-color: #2563eb;
  background: #eff6ff;
  color: #1d4ed8;
}

.quick-chip:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.source-detail h3 {
  margin: 10px 0;
}

.source-score {
  display: inline-flex;
  padding: 3px 8px;
  color: var(--claude-accent);
  background: var(--claude-surface);
  border-radius: 999px;
  font-size: 12px;
}

.source-snippet {
  color: var(--claude-muted);
  line-height: 1.8;
}

.source-detail dl {
  display: grid;
  gap: 12px;
  margin: 20px 0 0;
}

.source-detail dl > div {
  padding: 10px 12px;
  background: var(--claude-surface);
  border-radius: 8px;
}

.source-detail dt {
  color: var(--claude-muted);
  font-size: 12px;
}

.source-detail dd {
  margin: 4px 0 0;
  color: var(--claude-ink);
  font-size: 13.5px;
  overflow-wrap: anywhere;
}
</style>
