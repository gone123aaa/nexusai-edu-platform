<template>
  <div>
    <site-header />
    <main class="chat-page">
      <section class="chat-stage" aria-label="智能助教">
        <component :is="teachingView" v-if="teachingView" />
        <div v-else class="chat-placeholder">
          <p>智能助教即将上线，先去看看课程吧。</p>
        </div>
      </section>
    </main>
  </div>
</template>

<script setup>
import { defineAsyncComponent } from 'vue'

import SiteHeader from '@/components/SiteHeader.vue'

const teachingModules = import.meta.glob('./teaching/index.vue')
const teachingView = teachingModules['./teaching/index.vue']
  ? defineAsyncComponent(teachingModules['./teaching/index.vue'])
  : null
</script>

<style scoped>
.chat-page {
  width: min(94vw, 1520px);
  margin: 0 auto;
  padding: 16px 0 20px;
}

.chat-stage {
  height: calc(100vh - 98px);
  min-height: 540px;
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
  border-radius: 14px;
}

@media (max-width: 640px) {
  .chat-page {
    width: calc(100% - 20px);
    padding: 12px 0 16px;
  }

  .chat-stage {
    height: calc(100vh - 116px);
    min-height: 420px;
  }
}
</style>
