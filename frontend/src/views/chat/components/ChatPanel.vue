<template>
  <section class="chat-panel">
    <div ref="listRef" class="chat-list" role="log" aria-live="polite">
      <p v-if="messages.length === 0" class="chat-empty">{{ emptyText }}</p>

      <article
        v-for="message in messages"
        :key="message.id"
        class="chat-message"
        :class="`is-${message.role}`"
      >
        <div class="bubble">
          <p class="bubble-text">
            {{ message.text }}<span
              v-if="message.status === 'streaming'"
              class="caret"
              aria-hidden="true"
            ></span>
          </p>

          <slot name="extra" :message="message" />

          <ul
            v-if="message.role === 'assistant' && message.sources && message.sources.length > 0"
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
      <textarea
        v-model="draft"
        class="composer-input"
        :placeholder="placeholder"
        :disabled="disabled || loading"
        rows="2"
        @keydown.enter.exact.prevent="submit"
      ></textarea>
      <button v-if="loading" type="button" class="action-button is-stop" @click="emit('stop')">
        停止
      </button>
      <button v-else type="submit" class="action-button" :disabled="disabled || !draft.trim()">
        发送
      </button>
    </form>
  </section>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'

const props = defineProps({
  messages: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  error: { type: Object, default: null },
  placeholder: { type: String, default: '输入你的问题…' },
  disabled: { type: Boolean, default: false },
  emptyText: { type: String, default: '开始对话吧' }
})

const emit = defineEmits(['send', 'retry', 'stop', 'source-click'])

const draft = ref('')
const listRef = ref(null)

const visibleError = computed(() => {
  if (!props.error || props.error.kind === 'aborted') return null
  return props.error
})

function formatScore(score) {
  return typeof score === 'number' && Number.isFinite(score) ? score.toFixed(2) : ''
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
  max-width: min(680px, 82%);
  padding: 12px 16px;
  color: var(--claude-ink);
  background: var(--claude-surface);
  border-radius: 14px;
}

.is-user .bubble {
  color: #ffffff;
  background: var(--claude-accent);
}

.bubble-text {
  margin: 0;
  font-size: 14px;
  line-height: 1.65;
  word-break: break-word;
  white-space: pre-wrap;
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
  display: flex;
  gap: 10px;
  align-items: flex-end;
  padding: 14px 20px;
  border-top: 1px solid var(--claude-border);
}

.composer-input {
  flex: 1;
  padding: 10px 12px;
  color: var(--claude-ink);
  font-size: 14px;
  line-height: 1.5;
  resize: none;
  background: var(--claude-card);
  border: 1px solid var(--claude-control-border);
  border-radius: 10px;
}

.composer-input:disabled {
  background: var(--claude-surface);
}

.action-button {
  flex-shrink: 0;
  min-width: 72px;
  padding: 10px 16px;
  color: #ffffff;
  font-size: 14px;
  background: var(--claude-accent);
  border: none;
  border-radius: 10px;
  cursor: pointer;
}

.action-button:hover {
  background: var(--claude-accent-hover);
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
</style>
