<template>
  <div v-if="visible" class="sales-widget" :class="{ 'is-open': open }">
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
          aria-label="AI 选课助手"
          @keydown.esc.stop="close"
          @keydown.tab="cycleFocus"
        >
          <header class="sales-modal-header">
            <div class="sales-modal-title">
              <AssistantOrb class="sales-header-avatar" />
              <strong>AI 选课助手</strong>
            </div>
            <button
              ref="closeButton"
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
        ref="launcher"
        type="button"
        class="sales-fab"
        aria-haspopup="dialog"
        aria-label="打开 AI 选课助手"
        @click="openModal"
      >
        <AssistantOrb class="fab-orb" />
        <span class="fab-label">AI<span> 选课助手</span></span>
      </button>
    </transition>
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Close } from '@element-plus/icons-vue'
import AssistantOrb from './AssistantOrb.vue'

const SalesChat = defineAsyncComponent(() => import('@/views/chat/sales/index.vue'))

const route = useRoute()
const launcher = ref(null)
const closeButton = ref(null)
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
  nextTick(() => closeButton.value?.focus({ preventScroll: true }))
}

function close() {
  open.value = false
  nextTick(() => launcher.value?.focus({ preventScroll: true }))
}

function cycleFocus(event) {
  const controls = [...event.currentTarget.querySelectorAll('button:enabled, textarea:enabled, a[href]')]
    .filter(element => element.getClientRects().length)
  const first = controls[0]
  const last = controls.at(-1)
  if (event.target !== (event.shiftKey ? first : last)) return
  event.preventDefault()
  const target = event.shiftKey ? last : first
  target?.focus()
}
</script>

<style scoped>
.sales-fab {
  position: fixed;
  right: max(26px, env(safe-area-inset-right));
  bottom: calc(26px + env(safe-area-inset-bottom));
  z-index: 900;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 13px;
  height: 62px;
  padding: 0 20px 0 9px;
  color: #fff;
  background: linear-gradient(115deg, #132c47, #14213e 50%, #26234b) padding-box,
    linear-gradient(125deg, #90f9ff, #6683fb 45%, #cfb3ff 88%) border-box;
  border: 1.5px solid transparent;
  border-radius: 999px;
  box-shadow: 0 7px 24px #101e4430, 0 0 16px #5d8aff38, inset 0 1px 8px #87eaff20;
  cursor: pointer;
  transition: box-shadow .22s ease, transform .22s ease;
}
.fab-orb { font-size: 42px; }
.fab-label { font-size: 15px; font-weight: 600; letter-spacing: .03em; }
.sales-fab:hover, .sales-fab:focus-visible {
  box-shadow: 0 8px 22px #101e4433, 0 0 25px #78d9ff77, inset 0 0 14px #779aff44;
  transform: translateY(-2px);
}
.sales-fab:active { transform: scale(.97); }
:global(html:has(.sales-widget.is-open)) { overflow: hidden; }

.sales-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1000;
  display: grid;
  place-items: center;
  padding: 24px;
  background: rgb(24 21 18 / 42%);
  -webkit-backdrop-filter: blur(4px);
  backdrop-filter: blur(4px);
}

.sales-modal {
  display: flex;
  flex-direction: column;
  width: min(76vw, 1080px);
  height: min(80vh, var(--visible-height, 100dvh), 760px);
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

.sales-header-avatar { font-size: 36px; margin-right: 4px; }

.sales-modal-title strong {
  display: block;
  color: var(--claude-ink);
  font-size: 16px;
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

@media (max-height: 760px) {
  .sales-modal-body :deep(.chat-list) { padding-block: 10px; }
  .sales-modal-body :deep(.composer) { padding-block: 10px; }
}

@media (max-width: 800px), (max-height: 540px), (pointer: coarse) {
  .sales-modal-backdrop {
    padding: 0;
    top: var(--visible-top, 0px);
    bottom: auto;
    align-items: stretch;
  }

  .sales-modal {
    width: 100%;
    height: var(--visible-height, 100dvh);
    border: none;
    border-radius: 0;
  }

  .sales-modal-header {
    padding: calc(8px + env(safe-area-inset-top)) var(--page-gutter) 8px;
  }

  .sales-modal-body :deep(.chat-list) {
    padding: 14px var(--page-gutter);
  }

  .sales-modal-body :deep(.composer) {
    padding: 10px var(--page-gutter) calc(12px + env(safe-area-inset-bottom));
  }

  .sales-close-btn { width: 44px; height: 44px; }
}

@media (max-width: 800px), (max-height: 540px) {
  .sales-fab {
    width: 55px;
    height: 55px;
    padding: 0;
    right: max(16px, env(safe-area-inset-right));
    bottom: calc(16px + env(safe-area-inset-bottom));
  }
  .fab-orb { font-size: 37px; }
  .fab-label {
    position: absolute;
    bottom: -4px;
    right: -3px;
    background: #183766;
    color: white;
    border: 1px solid #9cf4ff;
    border-radius: 999px;
    padding: 1px 6px;
    font-size: 12px;
  }
  .fab-label span { display: none; }
}
@media (max-height: 450px) {
  .sales-modal-header { padding-block: 2px; }
  .sales-modal-body :deep(.composer) { padding-block: 6px calc(6px + env(safe-area-inset-bottom)); }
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
