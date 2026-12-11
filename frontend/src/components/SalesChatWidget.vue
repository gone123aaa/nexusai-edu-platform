<template>
  <div v-if="visible" class="sales-widget">
    <transition name="sales-modal">
      <div
        v-show="open"
        class="sales-modal-backdrop"
        @click.self="close"
      >
        <section
          class="sales-modal"
          role="dialog"
          aria-modal="true"
          aria-label="课程咨询顾问"
        >
          <header class="sales-modal-header">
            <div class="sales-modal-title">
              <img class="sales-header-avatar" :src="advisorAvatar" alt="">
              <strong>课程咨询顾问</strong>
            </div>
            <button
              type="button"
              class="sales-close-btn"
              aria-label="关闭课程咨询窗口"
              @click="close"
            >
              <el-icon :size="18"><Close /></el-icon>
            </button>
          </header>
          <div class="sales-modal-body">
            <SalesChat v-if="openedOnce" />
          </div>
        </section>
      </div>
    </transition>

    <transition name="sales-fab-fade">
      <button
        v-show="!open"
        type="button"
        class="sales-fab"
        aria-expanded="false"
        aria-label="打开课程咨询顾问"
        title="课程咨询顾问"
        @click="openModal"
      >
        <img class="sales-fab-avatar" :src="advisorAvatar" alt="">
        <span class="sales-online-dot" aria-hidden="true" />
      </button>
    </transition>
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Close } from '@element-plus/icons-vue'
import advisorAvatar from '@/assets/sales-advisor.jpg'

const SalesChat = defineAsyncComponent(() => import('@/views/chat/sales/index.vue'))

const route = useRoute()
const open = ref(false)
const openedOnce = ref(false)

// 仅在首页和所有课程页展示悬浮营销助手。
const visible = computed(() => route.path === '/' || route.path === '/courses')

watch(visible, (isVisible) => {
  if (!isVisible) open.value = false
})

function openModal() {
  openedOnce.value = true
  open.value = true
}

function close() {
  open.value = false
}

function handleKeydown(event) {
  if (event.key === 'Escape' && open.value) {
    close()
  }
}

onMounted(() => {
  window.addEventListener('keydown', handleKeydown)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleKeydown)
})
</script>

<style scoped>
.sales-fab {
  position: fixed;
  right: 26px;
  bottom: 26px;
  z-index: 900;
  display: grid;
  place-items: center;
  width: 64px;
  height: 64px;
  padding: 0;
  color: var(--claude-card);
  background: var(--claude-card);
  border: 2px solid var(--claude-accent);
  border-radius: 50%;
  box-shadow: 0 10px 28px rgb(31 30 28 / 22%);
  cursor: pointer;
  animation: sales-float 3.2s ease-in-out infinite;
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}

.sales-fab::before {
  content: '';
  position: absolute;
  inset: -4px;
  border: 2px solid var(--claude-accent);
  border-radius: 50%;
  opacity: 0;
  pointer-events: none;
  animation: sales-pulse-ring 2.6s ease-out infinite;
}

.sales-fab:hover {
  animation-play-state: paused;
  transform: translateY(-3px) scale(1.05);
  box-shadow: 0 14px 32px rgb(31 30 28 / 28%);
}

.sales-fab-avatar {
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: center 20%;
  border-radius: 50%;
  display: block;
}

.sales-online-dot {
  position: absolute;
  right: 2px;
  bottom: 2px;
  width: 13px;
  height: 13px;
  background: #22c55e;
  border: 2px solid var(--claude-card);
  border-radius: 50%;
  box-shadow: 0 1px 4px rgb(0 0 0 / 22%);
}

.sales-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1000;
  display: grid;
  place-items: center;
  padding: 24px;
  background: rgb(24 21 18 / 42%);
  backdrop-filter: blur(4px);
}

.sales-modal {
  display: flex;
  flex-direction: column;
  width: min(76vw, 1080px);
  height: min(76vh, 760px);
  overflow: hidden;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 18px;
  box-shadow: 0 24px 64px rgb(24 21 18 / 28%);
  will-change: transform, opacity;
}

.sales-modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 16px 24px;
  background: var(--claude-surface);
  border-bottom: 1px solid var(--claude-border);
}

.sales-modal-title {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.sales-header-avatar {
  width: 42px;
  height: 42px;
  flex: none;
  object-fit: cover;
  object-position: center 20%;
  border-radius: 50%;
  border: 1px solid var(--claude-border);
}

.sales-modal-title strong {
  display: block;
  color: var(--claude-ink);
  font-size: 16px;
  line-height: 1.3;
}

.sales-modal-title p {
  margin: 2px 0 0;
  color: var(--claude-muted);
  font-size: 13px;
  line-height: 1.3;
}

.sales-close-btn {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  padding: 0;
  color: var(--claude-muted);
  background: transparent;
  border: none;
  border-radius: 8px;
  cursor: pointer;
  transition: background-color 0.16s ease, color 0.16s ease;
}

.sales-close-btn:hover {
  color: var(--claude-ink);
  background: rgb(31 30 28 / 7%);
}

.sales-modal-body {
  flex: 1;
  min-height: 0;
}

.sales-modal-body :deep(.chat-panel) {
  min-height: 0;
  border: none;
  border-radius: 0;
}

.sales-modal-body :deep(.chat-list) {
  padding: 24px 28px;
}

.sales-modal-body :deep(.composer) {
  padding: 16px 24px;
}

.sales-modal-enter-active {
  transition: opacity 0.28s cubic-bezier(0.22, 1, 0.36, 1);
}

.sales-modal-leave-active {
  transition: opacity 0.24s cubic-bezier(0.4, 0, 1, 1);
}

.sales-modal-enter-active .sales-modal {
  transition: transform 0.32s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.28s cubic-bezier(0.22, 1, 0.36, 1);
}

.sales-modal-leave-active .sales-modal {
  transition: transform 0.24s cubic-bezier(0.4, 0, 1, 1), opacity 0.2s ease;
}

.sales-modal-enter-from,
.sales-modal-leave-to {
  opacity: 0;
}

.sales-modal-enter-from .sales-modal,
.sales-modal-leave-to .sales-modal {
  opacity: 0;
  transform: translate3d(14vw, 14vh, 0) scale(0.84);
}

.sales-fab-fade-enter-active,
.sales-fab-fade-leave-active {
  transition: opacity 0.2s ease, transform 0.2s ease;
}

.sales-fab-fade-enter-from,
.sales-fab-fade-leave-to {
  opacity: 0;
  transform: scale(0.85);
}

@keyframes sales-float {
  0%, 100% {
    transform: translateY(0);
  }

  50% {
    transform: translateY(-6px);
  }
}

@keyframes sales-pulse-ring {
  0% {
    opacity: 0.65;
    transform: scale(1);
  }

  70% {
    opacity: 0;
    transform: scale(1.26);
  }

  100% {
    opacity: 0;
    transform: scale(1.26);
  }
}

@media (max-width: 768px) {
  .sales-modal-backdrop {
    padding: 0;
    align-items: stretch;
  }

  .sales-modal {
    width: 100vw;
    height: 100dvh;
    max-height: 100dvh;
    border: none;
    border-radius: 0;
  }

  .sales-modal-header {
    padding: calc(12px + env(safe-area-inset-top)) 16px 12px;
  }

  .sales-modal-body :deep(.chat-list) {
    padding: 14px 12px;
  }

  .sales-modal-body :deep(.composer) {
    padding: 10px 12px calc(12px + env(safe-area-inset-bottom));
  }

  .sales-fab {
    width: 54px;
    height: 54px;
    right: 16px;
    bottom: calc(16px + env(safe-area-inset-bottom));
  }
}

@media (prefers-reduced-motion: reduce) {
  .sales-fab,
  .sales-fab::before {
    animation: none;
  }

  .sales-modal-enter-active,
  .sales-modal-leave-active,
  .sales-modal-enter-active .sales-modal,
  .sales-modal-leave-active .sales-modal,
  .sales-fab-fade-enter-active,
  .sales-fab-fade-leave-active {
    transition: none;
  }
}
</style>
