<template>
  <section class="teaching-chat">
    <aside class="history" aria-label="答疑会话列表">
      <header class="history-head">
        <h2>学习会话</h2>
        <el-button circle :icon="Plus" aria-label="新建会话" @click="newConversation" />
      </header>

      <div v-loading="conversationLoading" class="conversation-list">
        <button
          v-for="conversation in conversations"
          :key="conversation.conversationId"
          class="conversation-item"
          :class="{ active: conversation.conversationId === conversationId }"
          type="button"
          @click="selectConversation(conversation)"
        >
          <span class="conversation-title">{{ conversation.title || '未命名会话' }}</span>
          <span class="conversation-preview">{{ conversation.lastMessage }}</span>
          <span class="conversation-meta">
            {{ conversation.messageCount }} 条 · {{ formatDate(conversation.updatedAt) }}
          </span>
          <span
            class="delete-action"
            role="button"
            tabindex="0"
            aria-label="删除会话"
            @click.stop="removeConversation(conversation)"
            @keydown.enter.stop="removeConversation(conversation)"
          >
            <el-icon><Delete /></el-icon>
          </span>
        </button>

        <div v-if="!conversationLoading && !conversations.length" class="history-empty">
          <el-icon><ChatLineSquare /></el-icon>
          <p>还没有历史会话</p>
        </div>
      </div>

      <div v-if="conversationTotal > conversationPageSize" class="history-pagination">
        <el-pagination
          small
          layout="prev, pager, next"
          :current-page="conversationPage"
          :page-size="conversationPageSize"
          :total="conversationTotal"
          @current-change="loadConversations"
        />
      </div>
    </aside>

    <main class="chat-main">
      <header class="chat-head">
        <div class="chat-head-left">
          <el-button
            v-if="hasToken"
            class="mobile-history-btn"
            size="small"
            :icon="ChatLineSquare"
            @click="mobileHistoryOpen = true"
          >
            会话
          </el-button>
          <h1>{{ activeTitle }}</h1>
        </div>
        <el-button v-if="hasToken" class="new-chat-btn" :icon="Plus" @click="newConversation">
          新建会话
        </el-button>
        <el-button
          v-else
          type="primary"
          size="small"
          @click="router.push({ path: '/login', query: { redirect: '/chat?tab=teaching' } })"
        >
          登录后使用答疑
        </el-button>
      </header>

      <el-alert
        v-if="!hasToken"
        type="info"
        show-icon
        :closable="false"
        title="课后答疑需要登录学员账号后使用，请先登录。"
        style="margin-bottom: 12px"
      />

      <ChatPanel
        class="chat-panel"
        :messages="messages"
        :loading="streaming"
        :error="error"
        placeholder="请输入课程问题，例如：为什么需要多头注意力？"
        :disabled="!hasToken"
        :show-sources="true"
        empty-text="发起一个新的问题，助教会依据课件为你解答"
        @send="send"
        @retry="retry"
        @stop="abort"
        @source-click="openSource"
      />
    </main>

    <el-drawer
      v-model="mobileHistoryOpen"
      title="学习会话"
      direction="ltr"
      size="min(320px, 84vw)"
    >
      <div class="mobile-drawer-head">
        <el-button type="primary" :icon="Plus" style="width: 100%" @click="handleMobileNew">
          新建答疑会话
        </el-button>
      </div>
      <div v-loading="conversationLoading" class="conversation-list mobile-drawer-list">
        <button
          v-for="conversation in conversations"
          :key="conversation.conversationId"
          class="conversation-item"
          :class="{ active: conversation.conversationId === conversationId }"
          type="button"
          @click="handleMobileSelect(conversation)"
        >
          <span class="conversation-title">{{ conversation.title || '未命名会话' }}</span>
          <span class="conversation-preview">{{ conversation.lastMessage }}</span>
          <span class="conversation-meta">
            {{ conversation.messageCount }} 条 · {{ formatDate(conversation.updatedAt) }}
          </span>
          <span
            class="delete-action"
            role="button"
            tabindex="0"
            aria-label="删除会话"
            @click.stop="removeConversation(conversation)"
            @keydown.enter.stop="removeConversation(conversation)"
          >
            <el-icon><Delete /></el-icon>
          </span>
        </button>

        <div v-if="!conversationLoading && !conversations.length" class="history-empty">
          <el-icon><ChatLineSquare /></el-icon>
          <p>还没有历史会话</p>
        </div>
      </div>
    </el-drawer>

    <el-drawer v-model="sourceVisible" title="课件溯源" size="min(520px, 92vw)">
      <template v-if="selectedSource">
        <div class="source-detail">
          <span class="source-score">相关度 {{ formatScore(selectedSource.score) }}</span>
          <h3>{{ selectedSource.title }}</h3>
          <p class="source-snippet">{{ selectedSource.snippet }}</p>
          <dl>
            <div>
              <dt>课件</dt>
              <dd>{{ selectedSource.docName || '-' }}</dd>
            </div>
            <div v-if="selectedSource.pageLabel">
              <dt>原 PDF 页码</dt>
              <dd>{{ selectedSource.pageLabel }}</dd>
            </div>
            <div>
              <dt>章节</dt>
              <dd>{{ formatHeadingPath(selectedSource.headingPath) }}</dd>
            </div>
            <div>
              <dt>视频 ID</dt>
              <dd>{{ selectedSource.videoId || '无关联视频' }}</dd>
            </div>
            <div>
              <dt>切块 ID</dt>
              <dd>{{ selectedSource.chunkId || '-' }}</dd>
            </div>
          </dl>
        </div>
      </template>
    </el-drawer>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ChatLineSquare, Delete, Plus } from '@element-plus/icons-vue'
import { getToken, removeToken } from '@/utils/auth'
import {
  deleteTeachingConversation,
  getTeachingMessages,
  listTeachingConversations
} from '@/api/teaching'
import ChatPanel from '../components/ChatPanel.vue'
import { useChatStream } from '../components/useChatStream.js'

const route = useRoute()
const router = useRouter()
const conversations = ref([])
const conversationLoading = ref(false)
const conversationPage = ref(1)
const conversationPageSize = 20
const conversationTotal = ref(0)
const conversationId = ref('')
const messages = ref([])
const error = ref(null)
const lastQuestion = ref('')
const sourceVisible = ref(false)
const selectedSource = ref(null)
const mobileHistoryOpen = ref(false)
const hasToken = computed(() => Boolean(getToken()))

const activeTitle = computed(() => {
  const current = conversations.value.find(
    (item) => item.conversationId === conversationId.value
  )
  return current?.title || '新的答疑会话'
})

const { start, abort, streaming } = useChatStream({
  url: '/api/v1/teaching/ask',
  headers: () => ({ 'X-Mbz-Token': getToken() || '' }),
  onDelta(text) {
    const assistant = findActiveAssistant()
    if (assistant) {
      assistant.text += text
    }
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
      redirectToLogin()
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
  },
  onFinally() {
    loadConversations(conversationPage.value)
  }
})

function newConversation() {
  if (streaming.value) abort()
  conversationId.value = createConversationId()
  messages.value = []
  error.value = null
  lastQuestion.value = ''
}

function handleMobileNew() {
  mobileHistoryOpen.value = false
  newConversation()
}

async function handleMobileSelect(conversation) {
  mobileHistoryOpen.value = false
  await selectConversation(conversation)
}

async function loadConversations(page = 1) {
  if (!getToken()) {
    conversations.value = []
    conversationTotal.value = 0
    return
  }
  conversationLoading.value = true
  try {
    const { data } = await listTeachingConversations(page, conversationPageSize)
    conversations.value = data.items || []
    conversationPage.value = Number(data.page) || page
    conversationTotal.value = Number(data.total) || 0
  } catch (loadError) {
    ElMessage.error(loadError?.message || '会话列表加载失败')
  } finally {
    conversationLoading.value = false
  }
}

async function selectConversation(conversation) {
  if (streaming.value) abort()
  conversationId.value = conversation.conversationId
  error.value = null
  lastQuestion.value = ''
  try {
    const { data } = await getTeachingMessages(conversation.conversationId)
    messages.value = (data.items || []).map((item) => ({
      id: item.messageId,
      role: item.role,
      text: item.message,
      sources: Array.isArray(item.sources) ? item.sources : [],
      status: 'done'
    }))
  } catch (loadError) {
    messages.value = []
    ElMessage.error(loadError?.message || '会话消息加载失败')
  }
}

async function removeConversation(conversation) {
  try {
    await ElMessageBox.confirm(`确认删除“${conversation.title || '该会话'}”？`, '删除会话', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消'
    })
    await deleteTeachingConversation(conversation.conversationId)
    if (conversation.conversationId === conversationId.value) {
      newConversation()
    }
    await loadConversations(conversationPage.value)
  } catch (deleteError) {
    if (deleteError === 'cancel' || deleteError === 'close') return
    ElMessage.error(deleteError?.message || '删除会话失败')
  }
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

  try {
    await start({ conversationId: conversationId.value, question })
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

function redirectToLogin() {
  removeToken()
  const redirect = router.currentRoute.value.fullPath
  router.push({ path: '/login', query: { redirect } })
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

function formatDate(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '-'
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  }).format(date)
}

function formatScore(score) {
  const value = Number(score)
  return Number.isFinite(value) ? `${Math.round(value * 100)}%` : '-'
}

function formatHeadingPath(path) {
  return Array.isArray(path) ? path.join(' > ') : path || '-'
}

onMounted(async () => {
  await loadConversations()
  const initialConversationId = String(route.query.conversationId || '').trim()
  if (initialConversationId && getToken()) {
    const matched = conversations.value.find(
      (item) => item.conversationId === initialConversationId
    )
    await selectConversation(matched || { conversationId: initialConversationId })
  }
})
onBeforeUnmount(() => abort())
</script>

<style scoped>
.teaching-chat {
  display: grid;
  grid-template-columns: clamp(216px, 23vw, 280px) minmax(0, 1fr);
  grid-template-rows: minmax(0, 1fr);
  height: 100%;
  min-height: 0;
  overflow: hidden;
  border: 1px solid var(--claude-border);
  border-radius: 14px;
  background: var(--claude-card);
}

.history {
  display: flex;
  min-width: 0;
  min-height: 0;
  flex-direction: column;
  border-right: 1px solid var(--claude-border);
  background: var(--claude-surface);
}

.history-head,
.chat-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 20px;
}

.history-head {
  border-bottom: 1px solid var(--claude-border);
}

.history-head h2,
.chat-head h1 {
  margin: 0;
  color: var(--claude-ink);
  font-family: var(--claude-sans);
  font-weight: 500;
}

.history-head h2 {
  font-size: 15px;
}

.chat-head-left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.chat-head h1 {
  font-size: 18px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mobile-history-btn {
  display: none;
  flex-shrink: 0;
}

.mobile-drawer-head {
  margin-bottom: 12px;
}

.mobile-drawer-list {
  padding: 0;
}

.conversation-list {
  flex: 1;
  min-height: 180px;
  overflow-y: auto;
  padding: 8px;
}

.conversation-item {
  position: relative;
  display: flex;
  width: 100%;
  flex-direction: column;
  gap: 5px;
  margin: 0 0 4px;
  padding: 12px 34px 12px 14px;
  color: var(--claude-ink);
  text-align: left;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 10px;
  cursor: pointer;
  transition: background-color 0.2s ease, border-color 0.2s ease;
}

.conversation-item:hover,
.conversation-item.active {
  background: var(--claude-card);
  border-color: var(--claude-border);
}

.conversation-item.active {
  box-shadow: inset 3px 0 0 var(--claude-ink);
}

.conversation-title,
.conversation-preview {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.conversation-title {
  font-size: 14px;
  font-weight: 600;
}

.conversation-preview,
.conversation-meta {
  color: var(--claude-muted);
  font-size: 12px;
}

.delete-action {
  position: absolute;
  top: 10px;
  right: 8px;
  display: grid;
  width: 24px;
  height: 24px;
  place-items: center;
  color: var(--claude-muted);
  border-radius: 6px;
  opacity: 0;
}

.conversation-item:hover .delete-action,
.conversation-item:focus-within .delete-action {
  opacity: 1;
}

.delete-action:hover {
  color: var(--el-color-danger);
  background: var(--el-color-danger-light-9);
}

.history-empty {
  padding: 40px 16px;
  color: var(--claude-muted);
  text-align: center;
  font-size: 13px;
}

.history-empty .el-icon {
  margin-bottom: 8px;
  font-size: 24px;
}

.history-pagination {
  padding: 8px;
  overflow-x: auto;
  border-top: 1px solid var(--claude-border);
}

.chat-main {
  display: flex;
  min-width: 0;
  min-height: 0;
  flex-direction: column;
  background: var(--claude-card);
}

.chat-head {
  border-bottom: 1px solid var(--claude-border);
}

.chat-panel {
  flex: 1;
  min-height: 0;
  height: 100%;
}

.chat-main :deep(.chat-panel) {
  min-height: 0;
  border: none;
  border-radius: 0;
}

.source-detail h3 {
  margin: 10px 0;
  font-family: var(--claude-serif);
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
  margin: 22px 0 0;
}

.source-detail dl > div {
  padding: 12px;
  background: var(--claude-surface);
  border-radius: 8px;
}

.source-detail dt {
  color: var(--claude-muted);
  font-size: 12px;
}

.source-detail dd {
  margin: 5px 0 0;
  overflow-wrap: anywhere;
  color: var(--claude-ink);
  font-size: 14px;
}

@media (hover: none) {
  .delete-action {
    opacity: 0.72;
  }
}

@media (max-width: 800px), (max-height: 500px) {
  .teaching-chat {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: minmax(0, 1fr);
    min-height: 0;
    border: none;
    border-radius: 0;
  }

  .history {
    display: none;
  }

  .mobile-history-btn {
    display: inline-flex;
  }

  .chat-head {
    padding: 10px 12px;
  }

  .chat-head h1 {
    font-size: 15px;
  }

  .new-chat-btn {
    padding: 6px 10px;
    font-size: 12px;
  }
}
</style>
