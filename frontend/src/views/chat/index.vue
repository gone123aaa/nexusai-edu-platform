<template>
  <div>
    <site-header />
    <main class="chat-page">
      <header class="yj-heading chat-heading">
        <div>
          <p class="eyebrow">码帮主学院 · AI 助手</p>
          <h1>AI 助手</h1>
          <p class="subtitle">营销咨询与课程答疑，切换标签开始对话</p>
        </div>
      </header>

      <div class="chat-tabs" role="tablist" aria-label="AI 助手类型">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          type="button"
          role="tab"
          class="chat-tab"
          :class="{ 'is-active': active === tab.key }"
          :aria-selected="active === tab.key"
          @click="active = tab.key"
        >
          {{ tab.label }}
        </button>
      </div>

      <section v-show="active === 'sales'" class="chat-stage" role="tabpanel" aria-label="营销助手">
        <component :is="salesView" v-if="salesView" />
        <div v-else class="chat-placeholder">
          <p>营销助手正在建设中，敬请期待。</p>
        </div>
      </section>

      <section
        v-show="active === 'teaching'"
        class="chat-stage"
        role="tabpanel"
        aria-label="答疑助手"
      >
        <component :is="teachingView" v-if="teachingView && teachingActivated" />
        <div v-else-if="!teachingView" class="chat-placeholder">
          <p>答疑助手即将上线，先去看看课程吧。</p>
        </div>
      </section>
    </main>
  </div>
</template>

<script setup>
import { defineAsyncComponent, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import SiteHeader from '@/components/SiteHeader.vue'
import { getToken } from '@/utils/auth'

const route = useRoute()

const tabs = [
  { key: 'sales', label: '营销助手' },
  { key: 'teaching', label: '答疑助手' }
]

// 游客默认进营销，已登录学员默认进答疑；?tab=sales|teaching 可覆盖。
const defaultTab = getToken() ? 'teaching' : 'sales'
const active = ref(route.query.tab === 'sales' || route.query.tab === 'teaching'
  ? route.query.tab
  : defaultTab)
// 游客默认进营销标签时延迟挂载答疑组件，避免未登录即触发 /teaching/conversations 401 跳转
const teachingActivated = ref(active.value === 'teaching')

watch(active, (tab) => {
  if (tab === 'teaching') teachingActivated.value = true
})

// 两个标签页由各自负责人提供。用 glob 兼容“页面尚未合入”的过渡期：
// 文件存在时自动接入、无需再改本文件；不存在时显示占位内容。
const salesModules = import.meta.glob('./sales/index.vue')
const teachingModules = import.meta.glob('./teaching/index.vue')

const salesView = salesModules['./sales/index.vue']
  ? defineAsyncComponent(salesModules['./sales/index.vue'])
  : null
const teachingView = teachingModules['./teaching/index.vue']
  ? defineAsyncComponent(teachingModules['./teaching/index.vue'])
  : null

watch(
  () => route.query.tab,
  (tab) => {
    if (tab === 'sales' || tab === 'teaching') active.value = tab
  }
)
</script>

<style scoped>
.chat-page {
  max-width: 1080px;
  margin: 0 auto;
  padding: 32px 24px 64px;
}

.chat-heading {
  margin-bottom: 20px;
}

.chat-tabs {
  display: inline-flex;
  gap: 6px;
  padding: 4px;
  margin-bottom: 16px;
  background: var(--claude-surface);
  border: 1px solid var(--claude-border);
  border-radius: 12px;
}

.chat-tab {
  padding: 8px 18px;
  color: var(--claude-muted);
  font-size: 14px;
  background: transparent;
  border: none;
  border-radius: 9px;
  cursor: pointer;
}

.chat-tab:hover {
  color: var(--claude-ink);
}

.chat-tab.is-active {
  color: var(--claude-ink);
  background: var(--claude-card);
  box-shadow: 0 1px 2px rgb(31 30 28 / 8%);
}

.chat-stage {
  height: calc(100vh - 320px);
  min-height: 420px;
}

.chat-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: var(--claude-muted);
  font-size: 14px;
  background: var(--claude-card);
  border: 1px dashed var(--claude-border);
  border-radius: 16px;
}

@media (max-width: 640px) {
  .chat-page {
    padding: 20px 14px 40px;
  }

  .chat-stage {
    height: calc(100vh - 240px);
    min-height: 360px;
  }
}
</style>
