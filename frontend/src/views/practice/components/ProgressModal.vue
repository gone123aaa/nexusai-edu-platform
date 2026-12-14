<template>
  <el-dialog
    v-model="visible"
    class="progress-modal"
    :close-on-click-modal="false"
    :close-on-press-escape="false"
    :show-close="false"
    :append-to-body="true"
    align-center
  >
    <template #header>
      <div class="progress-header">
        <div class="progress-title">{{ title }}</div>
        <div v-if="summary" class="progress-summary">{{ summary }}</div>
      </div>
    </template>

    <div class="progress-body">
      <div class="progress-timer" aria-live="polite">
        <span class="progress-timer-dot" aria-hidden="true" />
        <span class="progress-timer-text">{{ elapsedText }}</span>
      </div>

      <div class="progress-indeterminate" role="progressbar" aria-label="处理进度">
        <span class="progress-indeterminate-bar" />
      </div>

      <ol class="progress-stages">
        <li
          v-for="(stage, index) in stages"
          :key="index"
          class="progress-stage"
          :class="`is-${stage.state}`"
        >
          <span class="progress-stage-mark" aria-hidden="true" />
          <span class="progress-stage-text">{{ stage.text }}</span>
        </li>
      </ol>

      <p class="progress-hint">{{ WAIT_HINT }}</p>
      <p v-if="comfort" class="progress-comfort">{{ COMFORT_HINT }}</p>
    </div>
  </el-dialog>
</template>

<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import {
  COMFORT_HINT,
  WAIT_HINT,
  formatElapsed,
  needComfort,
  stageStates
} from './progressStages'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  scene: { type: String, default: 'practice' },
  title: { type: String, default: '正在处理，请稍候' },
  summary: { type: String, default: '' }
})
const emit = defineEmits(['update:modelValue'])

const visible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value)
})

const elapsedSeconds = ref(0)
let timerId = null

function clearTimer() {
  if (timerId !== null) {
    clearInterval(timerId)
    timerId = null
  }
}

function startTimer() {
  clearTimer()
  elapsedSeconds.value = 0
  timerId = setInterval(() => {
    elapsedSeconds.value += 1
  }, 1000)
}

// 打开即计时、关闭即停表；组件卸载时兜底清理，杜绝内存泄漏。
watch(
  () => props.modelValue,
  (open) => {
    if (open) startTimer()
    else clearTimer()
  },
  { immediate: true }
)
onUnmounted(clearTimer)

const elapsedText = computed(() => formatElapsed(elapsedSeconds.value))
const stages = computed(() => stageStates(props.scene, elapsedSeconds.value))
const comfort = computed(() => needComfort(elapsedSeconds.value))
</script>

<style>
/* 非 scoped：el-dialog 通过 class 透传，内部节点用 .progress-modal 前缀隔离 */
.progress-modal {
  width: min(92vw, 440px) !important;
  max-width: 100%;
  border-radius: 12px;
  background: var(--claude-card);
}
.progress-modal .el-dialog__header {
  padding: 22px 24px 14px;
  border-bottom: 1px solid var(--claude-border);
}
.progress-modal .el-dialog__body {
  padding: 22px 24px 24px;
}
.progress-header {
  display: grid;
  gap: 6px;
}
.progress-title {
  color: var(--claude-ink);
  font-size: 17px;
  font-weight: 600;
}
.progress-summary {
  color: var(--claude-muted);
  font-size: 13px;
  line-height: 1.5;
}
.progress-timer {
  display: flex;
  align-items: center;
  gap: 10px;
}
.progress-timer-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--claude-accent);
  animation: progress-pulse 1.2s ease-in-out infinite;
}
.progress-timer-text {
  color: var(--claude-ink);
  font-size: 22px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.progress-indeterminate {
  position: relative;
  height: 6px;
  margin-top: 16px;
  border-radius: 999px;
  background: var(--claude-accent-soft);
  overflow: hidden;
}
.progress-indeterminate-bar {
  position: absolute;
  top: 0;
  left: 0;
  width: 35%;
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, transparent, var(--claude-accent), transparent);
  animation: progress-slide 1.6s ease-in-out infinite;
}
.progress-stages {
  display: grid;
  gap: 12px;
  margin: 20px 0 0;
  padding: 0;
  list-style: none;
}
.progress-stage {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  color: var(--claude-muted);
  font-size: 13px;
  line-height: 18px;
}
.progress-stage.is-active .progress-stage-text {
  color: var(--claude-ink);
  font-weight: 500;
}
.progress-stage.is-pending {
  opacity: 0.6;
}
.progress-stage-mark {
  position: relative;
  flex: 0 0 18px;
  box-sizing: border-box;
  width: 18px;
  height: 18px;
  border-radius: 50%;
}
.progress-stage.is-done .progress-stage-mark {
  background: var(--claude-accent);
  border: 1px solid var(--claude-accent);
}
.progress-stage.is-done .progress-stage-mark::after {
  content: '✓';
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  color: var(--claude-card);
  font-size: 11px;
}
.progress-stage.is-active .progress-stage-mark {
  border: 2px solid var(--claude-accent-soft);
  border-top-color: var(--claude-accent);
  animation: progress-spin 0.8s linear infinite;
}
.progress-stage.is-pending .progress-stage-mark {
  background: var(--claude-surface);
  border: 1px solid var(--claude-border-hover);
}
.progress-hint {
  margin: 20px 0 0;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--claude-surface);
  color: var(--claude-muted);
  font-size: 12px;
  line-height: 1.6;
}
.progress-comfort {
  margin: 10px 0 0;
  color: var(--claude-accent);
  font-size: 12px;
  line-height: 1.6;
}
@keyframes progress-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.35; }
}
@keyframes progress-slide {
  0% { transform: translateX(-100%); }
  100% { transform: translateX(390%); }
}
@keyframes progress-spin {
  to { transform: rotate(360deg); }
}
@media (max-width: 640px) {
  .progress-modal .el-dialog__header {
    padding: 18px 18px 12px;
  }
  .progress-modal .el-dialog__body {
    padding: 18px;
  }
}
</style>
