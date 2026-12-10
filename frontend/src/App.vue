<template>
  <router-view />
</template>

<script setup>
import { onMounted } from 'vue'
import { loadSubjectTree } from '@/constants/subjects'

// 分类树全应用只加载一次（D-20：唯一来源营销后端接口）。
onMounted(loadSubjectTree)
</script>
