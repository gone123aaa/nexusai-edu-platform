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
  height: calc(var(--visible-height, 100vh) - var(--site-header-height) - 36px);
  min-height: 0;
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

@media (max-width: 800px), (max-height: 500px) {
  .chat-page {
    width: 100%;
    padding: 0;
  }

  .chat-stage {
    height: calc(var(--visible-height, 100dvh) - var(--site-header-height));
    padding-inline: env(safe-area-inset-left) env(safe-area-inset-right);
    min-height: 0;
  }
}
</style>
