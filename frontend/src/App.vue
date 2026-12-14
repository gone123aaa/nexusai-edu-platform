<template>
  <router-view v-slot="{ Component, route }">
    <transition name="page-fade" mode="out-in">
      <component :is="Component" :key="route.path" />
    </transition>
  </router-view>
  <SalesChatWidget />
</template>

<script setup>
import { onBeforeUnmount, onMounted } from 'vue'
import SalesChatWidget from '@/components/SalesChatWidget.vue'
import { loadSubjectTree } from '@/constants/subjects'

// 分类树全应用只加载一次（D-20：唯一来源营销后端接口）。
onMounted(loadSubjectTree)

// Safari 弹出软键盘时只缩小 visualViewport。缩放页面时保留浏览器原生行为。
const viewport = window.visualViewport
function syncViewport() {
  const style = document.documentElement.style
  const visible = viewport.scale === 1
  style.setProperty('--visible-height', visible ? `${viewport.height}px` : '')
  style.setProperty('--visible-top', visible ? `${viewport.offsetTop}px` : '')
}

onMounted(() => {
  if (!viewport) return
  syncViewport()
  viewport.addEventListener('resize', syncViewport)
  viewport.addEventListener('scroll', syncViewport)
})

onBeforeUnmount(() => {
  viewport?.removeEventListener('resize', syncViewport)
  viewport?.removeEventListener('scroll', syncViewport)
  document.documentElement.style.removeProperty('--visible-height')
  document.documentElement.style.removeProperty('--visible-top')
})
</script>

<style>
.page-fade-enter-active,
.page-fade-leave-active {
  transition: opacity 0.22s cubic-bezier(0.22, 1, 0.36, 1), transform 0.22s cubic-bezier(0.22, 1, 0.36, 1);
}

.page-fade-enter-from {
  opacity: 0;
  transform: translateY(6px);
}

.page-fade-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
</style>
