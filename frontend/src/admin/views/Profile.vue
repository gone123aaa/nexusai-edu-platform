<template>
  <section class="profile-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">账号信息</p>
        <h1>我的后台账号</h1>
        <p class="subtitle">当前登录身份与可访问模块</p>
      </div>
    </header>

    <el-card shadow="never" class="profile-card">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="用户 ID">{{ store.user?.userId || '-' }}</el-descriptions-item>
        <el-descriptions-item label="用户名">{{ store.username || '-' }}</el-descriptions-item>
        <el-descriptions-item label="角色">
          <el-tag type="primary">{{ roleLabel }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="可访问模块">
          <template v-if="visibleModules.length">
            <el-tag v-for="m in visibleModules" :key="m.key" class="module-tag" type="info">
              {{ m.title }}
            </el-tag>
          </template>
          <span v-else>-</span>
        </el-descriptions-item>
      </el-descriptions>
    </el-card>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import { useAdminStore, MODULES } from '../stores/admin'

const store = useAdminStore()
const roleLabel = computed(() => ({ admin: '超级管理员', teacher: '助教', sales: '营销客服' })[store.role] || store.role)
const visibleModules = computed(() => store.menus.map((key) => MODULES.find((m) => m.key === key)).filter(Boolean))
</script>

<style scoped>
.page-heading { margin-bottom: 20px; }
.eyebrow { margin: 0 0 8px; color: #2f6feb; font-size: 13px; letter-spacing: .08em; }
h1 { margin: 0; font-size: 26px; }
.subtitle { margin: 8px 0 0; color: #8a8f99; font-size: 14px; }
.profile-card { max-width: 720px; }
.module-tag { margin-right: 8px; margin-bottom: 4px; }
</style>
