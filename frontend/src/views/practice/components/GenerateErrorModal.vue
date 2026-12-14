<template>
  <el-dialog
    v-model="visible"
    class="generate-error-modal"
    :show-close="false"
    :close-on-click-modal="false"
    :close-on-press-escape="false"
    :append-to-body="true"
    align-center
    width="min(92vw, 420px)"
  >
    <template #header>
      <div class="error-header">
        <span class="error-icon" aria-hidden="true">!</span>
        <span class="error-title">{{ title }}</span>
      </div>
    </template>

    <div class="error-body">
      <p class="error-message">{{ message }}</p>
      <p class="error-hint">{{ hint }}</p>
    </div>

    <template #footer>
      <el-button type="primary" @click="close">我知道了</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed } from 'vue'
import { GENERATE_BUSY_MESSAGE } from './generateError'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  scene: { type: String, default: 'practice' },
  message: { type: String, default: GENERATE_BUSY_MESSAGE }
})
const emit = defineEmits(['update:modelValue'])

const visible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value)
})

const title = computed(() =>
  props.scene === 'exam' ? '章节考试生成失败' : '自主练习生成失败'
)
const hint = computed(() => '本次未生成试卷，未进入作答页面。请稍后重试，或返回个人中心。')

function close() {
  visible.value = false
}
</script>

<style>
/* 非 scoped：el-dialog 通过 class 透传，内部节点用 .generate-error-modal 前缀隔离 */
.generate-error-modal {
  max-width: 100%;
  border-radius: 12px;
  background: var(--claude-card);
}
.generate-error-modal .el-dialog__header {
  padding: 22px 24px 14px;
  border-bottom: 1px solid var(--claude-border);
}
.generate-error-modal .el-dialog__body {
  padding: 22px 24px 8px;
}
.generate-error-modal .el-dialog__footer {
  padding: 8px 24px 22px;
}
.error-header {
  display: flex;
  align-items: center;
  gap: 10px;
}
.error-icon {
  display: inline-grid;
  place-items: center;
  flex: 0 0 22px;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: #f56c6c;
  color: #fff;
  font-size: 14px;
  font-weight: 700;
}
.error-title {
  color: var(--claude-ink);
  font-size: 17px;
  font-weight: 600;
}
.error-body {
  display: grid;
  gap: 10px;
}
.error-message {
  margin: 0;
  color: var(--claude-ink);
  font-size: 15px;
  line-height: 1.6;
}
.error-hint {
  margin: 0;
  color: var(--claude-muted);
  font-size: 13px;
  line-height: 1.6;
}
@media (max-width: 640px) {
  .generate-error-modal .el-dialog__header {
    padding: 18px 18px 12px;
  }
  .generate-error-modal .el-dialog__body {
    padding: 18px 18px 6px;
  }
  .generate-error-modal .el-dialog__footer {
    padding: 6px 18px 18px;
  }
}
</style>
