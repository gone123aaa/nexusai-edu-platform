<template>
  <router-view v-slot="{ Component, route }">
    <transition name="page-fade" mode="out-in">
      <component :is="Component" :key="route.path" />
    </transition>
  </router-view>
  <SalesChatWidget />
</template>

<script setup>
import { onMounted } from 'vue'
import SalesChatWidget from '@/components/SalesChatWidget.vue'
import { loadSubjectTree } from '@/constants/subjects'

// 分类树全应用只加载一次（D-20：唯一来源营销后端接口）。
onMounted(loadSubjectTree)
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
