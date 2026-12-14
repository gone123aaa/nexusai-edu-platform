<template>
  <section class="chat-panel">
    <div ref="listRef" class="chat-list" role="log" aria-live="polite">
      <slot v-if="messages.length === 0" name="empty" :prefill="prefill" :has-draft="!!draft.trim()">
        <p class="chat-empty">{{ emptyText }}</p>
      </slot>

      <article
        v-for="message in messages"
        :key="message.id"
        class="chat-message"
        :class="`is-${message.role}`"
      >
        <div class="bubble">
          <div
            v-if="message.role === 'assistant' && message.status === 'streaming'"
            class="thinking-bar is-active"
            aria-live="polite"
          >
            <span class="thinking-dot" aria-hidden="true" />
            <span class="thinking-shimmer">{{ getStageLabel(message) }}</span>
            <span class="thinking-time">{{ getElapsedSeconds(message) }}s</span>
          </div>
          <div
            v-else-if="message.role === 'assistant' && message.status === 'done' && finishedDurations[message.id]"
            class="thinking-bar is-done"
          >
            <span>已思考 {{ finishedDurations[message.id] }}s</span>
          </div>

          <AssistantReply
            v-if="message.role === 'assistant' && message.status === 'done'"
            class="bubble-text"
            :text="message.text"
          />
          <p v-else-if="message.text || message.status !== 'streaming'" class="bubble-text">
            {{ message.text }}<span
              v-if="message.status === 'streaming' && message.text"
              class="caret"
              aria-hidden="true"
            ></span>
          </p>

          <slot name="extra" :message="message" />

          <ul
            v-if="showSources && message.role === 'assistant' && message.sources && message.sources.length > 0"
            class="source-list"
          >
            <li
              v-for="(source, index) in message.sources"
              :key="source.chunkId || source.faqId || index"
            >
              <button type="button" class="source-item" @click="emit('source-click', source)">
                <span class="source-title">{{ source.title }}</span>
                <span class="source-snippet">{{ source.snippet }}</span>
                <span v-if="formatScore(source.score)" class="source-score">
                  {{ formatScore(source.score) }}
                </span>
              </button>
            </li>
          </ul>

          <p v-if="message.status === 'aborted'" class="bubble-status">已取消</p>
        </div>
      </article>
    </div>

    <div v-if="visibleError" class="chat-error" role="alert">
      <span class="chat-error-text">{{ visibleError.message }}</span>
      <button type="button" class="text-button" @click="emit('retry')">重试</button>
    </div>

    <form class="composer" @submit.prevent="submit">
      <div class="composer-box">
        <div class="composer-inner">
          <textarea
            ref="composerInput"
            v-model="draft"
            class="composer-input"
            :placeholder="placeholder"
            :disabled="disabled || loading"
            rows="2"
            @keydown.enter.exact="onEnter"
          ></textarea>
          <div class="composer-actions">
            <button v-if="loading" type="button" class="action-button is-stop" @click="emit('stop')">
              停止
            </button>
            <button v-else type="submit" class="action-button" :disabled="disabled || !draft.trim()">
              发送
            </button>
          </div>
        </div>
      </div>
    </form>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import AssistantReply from './AssistantReply.vue'

const props = defineProps({
  messages: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  error: { type: Object, default: null },
  placeholder: { type: String, default: '输入你的问题…' },
  disabled: { type: Boolean, default: false },
  emptyText: { type: String, default: '开始对话吧' },
  showSources: { type: Boolean, default: false }
})

const emit = defineEmits(['send', 'retry', 'stop', 'source-click'])

const draft = ref('')
const listRef = ref(null)
const nowTick = ref(Date.now())
const objectStartTimes = new WeakMap()
const finishedDurations = reactive({})
let timerId = null

function syncTimers() {
  const now = Date.now()
  let hasStreaming = false
  for (const msg of props.messages) {
    if (msg.role !== 'assistant') continue
    if (msg.status === 'streaming') {
      hasStreaming = true
      if (!objectStartTimes.has(msg)) {
        objectStartTimes.set(msg, now)
      }
    } else if (msg.status === 'done' && objectStartTimes.has(msg)) {
      finishedDurations[msg.id] = Math.max(1, Math.round((now - objectStartTimes.get(msg)) / 1000))
      objectStartTimes.delete(msg)
    } else if ((msg.status === 'aborted' || msg.status === 'error') && objectStartTimes.has(msg)) {
      objectStartTimes.delete(msg)
    }
  }
  if (hasStreaming && !timerId) {
    nowTick.value = now
    timerId = window.setInterval(() => {
      nowTick.value = Date.now()
    }, 250)
  } else if (!hasStreaming && timerId) {
    window.clearInterval(timerId)
    timerId = null
  }
}

function getElapsedMs(message) {
  const started = objectStartTimes.get(message)
  if (!started) return 0
  return Math.max(0, nowTick.value - started)
}

function getElapsedSeconds(message) {
  return Math.floor(getElapsedMs(message) / 1000)
}

function getStageLabel(message) {
  if (message.stageLabel) return message.stageLabel
  if (message.text && message.text.length > 0) return '正在生成回复'
  if (getElapsedMs(message) < 1200) return '正在检索'
  return '正在思考'
}

watch(
  () => props.messages.map((m) => `${m.id}:${m.status}`).join('|'),
  syncTimers,
  { immediate: true }
)

onBeforeUnmount(() => {
  if (timerId) {
    window.clearInterval(timerId)
    timerId = null
  }
})

const visibleError = computed(() => {
  if (!props.error || props.error.kind === 'aborted') return null
  return props.error
})

function formatScore(score) {
  return typeof score === 'number' && Number.isFinite(score) ? score.toFixed(2) : ''
}

const composerInput = ref(null)

function prefill(question) {
  if (draft.value.trim() || props.loading || props.disabled) return
  draft.value = question
  composerInput.value?.focus({ preventScroll: true })
}

function onEnter(event) {
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  submit()
}

function submit() {
  const text = draft.value.trim()
  if (!text || props.loading || props.disabled) return
  emit('send', text)
  draft.value = ''
}

async function scrollToBottom() {
  await nextTick()
  const list = listRef.value
  if (list) list.scrollTop = list.scrollHeight
}

watch(
  () => [props.messages.length, props.messages.at(-1)?.text?.length, props.messages.at(-1)?.status],
  scrollToBottom,
  { flush: 'post' }
)
</script>

<style scoped>
.chat-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 360px;
  overflow: hidden;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 16px;
}

.chat-list {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 14px;
  padding: 20px;
  overflow-y: auto;
}

.chat-empty {
  margin: auto;
  color: var(--claude-muted);
  font-size: 14px;
}

.chat-message {
  display: flex;
}

.chat-message.is-user {
  justify-content: flex-end;
}

.bubble {
  min-width: 0;
  overflow-wrap: anywhere;
  max-width: min(760px, 80%);
  padding: 13px 18px;
  color: var(--claude-ink);
  background: var(--claude-surface);
  border-radius: 14px;
}

.is-user .bubble {
  color: #ffffff;
  background: var(--claude-ink);
}

.bubble-text {
  margin: 0;
  font-size: 14px;
  line-height: 1.65;
  word-break: break-word;
  white-space: pre-wrap;
}

.thinking-bar {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  line-height: 1.4;
  user-select: none;
}

.thinking-bar + .bubble-text {
  margin-top: 8px;
}

.thinking-bar.is-done {
  color: var(--claude-muted-light);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.thinking-dot {
  width: 6px;
  height: 6px;
  flex: none;
  border-radius: 50%;
  background: var(--claude-accent);
  animation: thinking-pulse 1.4s ease-in-out infinite;
}

.thinking-shimmer {
  font-weight: 500;
  background: linear-gradient(
    90deg,
    #8c939e 0%,
    #8c939e 35%,
    #111317 50%,
    #8c939e 65%,
    #8c939e 100%
  );
  background-size: 240% 100%;
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  animation: thinking-shimmer 1.8s linear infinite;
}

.thinking-time {
  color: var(--claude-muted-light);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

@keyframes thinking-shimmer {
  0% {
    background-position: 100% 0;
  }

  100% {
    background-position: -140% 0;
  }
}

@keyframes thinking-pulse {
  0%, 100% {
    opacity: 0.4;
    transform: scale(0.85);
  }

  50% {
    opacity: 1;
    transform: scale(1.15);
  }
}

.caret {
  display: inline-block;
  width: 7px;
  height: 15px;
  margin-left: 3px;
  vertical-align: -2px;
  background: var(--claude-accent);
  animation: caret-blink 1s steps(2, start) infinite;
}

.bubble-status {
  margin: 8px 0 0;
  color: var(--claude-muted);
  font-size: 12px;
}

.source-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 12px 0 0;
  padding: 12px 0 0;
  list-style: none;
  border-top: 1px solid var(--claude-border);
}

.source-item {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 4px 10px;
  width: 100%;
  padding: 8px 10px;
  text-align: left;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 10px;
  cursor: pointer;
}

.source-item:hover {
  border-color: var(--claude-border-hover);
}

.source-title {
  overflow: hidden;
  color: var(--claude-ink);
  font-size: 13px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.source-snippet {
  display: -webkit-box;
  grid-column: 1 / -1;
  overflow: hidden;
  color: var(--claude-muted);
  font-size: 12px;
  line-height: 1.5;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.source-score {
  color: var(--claude-muted-light);
  font-size: 12px;
}

.chat-error {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
  padding: 10px 20px;
  color: var(--claude-accent-ink);
  font-size: 13px;
  background: var(--claude-accent-soft);
  border-top: 1px solid var(--claude-border);
}

.chat-error-text {
  overflow: hidden;
  text-overflow: ellipsis;
}

.text-button {
  flex-shrink: 0;
  padding: 0;
  color: var(--claude-accent-ink);
  font-size: 13px;
  background: none;
  border: none;
  text-decoration: underline;
  cursor: pointer;
}

.composer {
  padding: 18px 24px 22px;
  background: var(--claude-card);
  border-top: 1px solid var(--claude-border);
}

.composer-box {
  position: relative;
  border-radius: 16px;
  padding: 2px;
  background: var(--claude-control-border);
  transition: background 0.25s ease;
}

.composer-box::before,
.composer-box::after {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: 16px;
  background: linear-gradient(90deg, #4974df, #26b8bb, #8b74ec, #4974df);
  background-size: 200% 100%;
  background-position: 0% 50%;
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.3s ease;
}

.composer-box::after {
  inset: -4px;
  border-radius: 20px;
  filter: blur(14px);
  z-index: 0;
}

.composer-box::before {
  z-index: 1;
}

.composer-box:focus-within::before {
  opacity: 1;
  animation: rgb-flow 4s linear infinite;
}

.composer-box:focus-within::after {
  opacity: 0.58;
  animation: rgb-flow 4s linear infinite;
}

.composer-inner {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: flex-end;
  gap: 10px;
  padding: 10px 12px 10px 16px;
  background: var(--claude-surface);
  border-radius: 14.5px;
  transition: background-color 0.22s ease;
}

.composer-box:focus-within .composer-inner {
  background: var(--claude-card);
}

.composer-input {
  flex: 1;
  min-width: 0;
  padding: 4px 0;
  color: var(--claude-ink);
  font-size: 14px;
  line-height: 1.6;
  resize: none;
  background: transparent;
  border: none;
}

.composer-input:focus,
.composer-input:focus-visible {
  outline: none;
  border: none;
  box-shadow: none;
}

.composer-input:disabled {
  background: transparent;
}

.composer-actions {
  display: flex;
  align-items: center;
  flex-shrink: 0;
  padding-bottom: 2px;
}

.action-button {
  flex-shrink: 0;
  min-width: 72px;
  height: 36px;
  padding: 0 18px;
  color: #ffffff;
  font-size: 13px;
  font-weight: 500;
  background: var(--claude-ink);
  border: none;
  border-radius: 999px;
  cursor: pointer;
  transition: background-color 0.2s ease, transform 0.2s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.2s ease;
}

.action-button:hover:not(:disabled) {
  background: #2a2e35;
  transform: translateY(-1px);
}

@keyframes rgb-flow {
  0% {
    background-position: 0% 50%;
  }

  100% {
    background-position: 200% 50%;
  }
}

.action-button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.action-button.is-stop {
  color: var(--claude-ink);
  background: var(--claude-surface);
}

@keyframes caret-blink {
  to {
    visibility: hidden;
  }
}

@media (max-width: 640px), (max-height: 500px) {
  .chat-list {
    padding: 14px 12px;
    gap: 14px;
  }

  .bubble {
    max-width: 88%;
    padding: 10px 13px;
    border-radius: 12px;
  }

  .bubble-text {
    font-size: 14.5px;
    line-height: 1.65;
  }

  .composer {
    padding: 10px 12px calc(12px + env(safe-area-inset-bottom));
  }

  .composer-inner {
    padding: 8px 10px 8px 12px;
    gap: 8px;
  }

  /* 16px prevents iOS Safari automatic zoom-in on input focus */
  .composer-input {
    font-size: 16px;
    line-height: 1.5;
  }

  .action-button {
    min-width: 62px;
    height: 40px;
    padding: 0 14px;
    font-size: 13px;
  }

  .chat-error {
    padding: 8px 12px;
    font-size: 12px;
  }
}
</style>
