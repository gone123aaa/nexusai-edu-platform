<template>
  <!-- 仅使用禁用 HTML 和链接的渲染结果。用户消息与流式片段在 ChatPanel 中按纯文本显示。 -->
  <div class="formatted" v-html="html" />
</template>

<script setup>
import { computed } from 'vue'
import { renderAssistantText } from './assistantText.js'

const props = defineProps({ text: { type: String, default: '' } })
// 新消息逐字更新时，已结束的回复无需重复解析。
const html = computed(() => renderAssistantText(props.text))
</script>

<style scoped>
.formatted.bubble-text { white-space: normal; line-height: 1.75; }
.formatted :deep(> :first-child) { margin-top: 0; }
.formatted :deep(> :last-child) { margin-bottom: 0; }
.formatted :deep(:is(h1, h2, h3, h4, h5, h6)) { font-size: 1.1em; margin: 1em 0 .4em; }
.formatted :deep(:is(ul, ol)) { padding-left: 1.5em; }
.formatted :deep(code) { font: .95em/1.65 Consolas, monospace; }
.formatted :deep(:not(pre) > code) { padding: 2px 4px; background: #e4ebf5; border-radius: 4px; }
.formatted :deep(pre), .formatted :deep(table) {
  display: block;
  overflow: auto;
  max-width: 100%;
  border-radius: 9px;
}
.formatted :deep(pre) { padding: 14px; background: #16233a; color: #edf6ff; white-space: pre; }
.formatted :deep(table) { border-collapse: collapse; background: white; }
.formatted :deep(:is(th, td)) { padding: 6px 12px; border: 1px solid var(--claude-border); min-width: 6em; }
.formatted :deep(th) { background: #e8eff8; }
</style>
