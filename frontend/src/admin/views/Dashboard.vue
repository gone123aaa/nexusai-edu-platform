<template>
  <div class="admin-layout">
    <aside class="admin-sidebar">
      <div class="sidebar-brand">
        <span class="brand-mark" aria-hidden="true">码</span>
        <span>码帮智管理台</span>
      </div>
      <el-menu
        :default-active="route.name"
        router
        class="sidebar-menu"
        background-color="#1f2430"
        text-color="#c7ccd6"
        active-text-color="#ffffff"
      >
        <el-menu-item
          v-for="item in visibleModules"
          :key="item.key"
          :index="item.key"
        >
          <span>{{ item.title }}</span>
        </el-menu-item>
        <el-menu-item index="documents">
          <span>知识库导入</span>
        </el-menu-item>
        <el-menu-item v-if="store.can('courses')" index="danmaku">
          <span>弹幕管理</span>
        </el-menu-item>
        <el-menu-item index="AdminProfile">
          <span>账号信息</span>
        </el-menu-item>
      </el-menu>
      <div class="sidebar-foot">后台管理</div>
    </aside>

    <div class="admin-main">
      <header class="admin-topbar">
        <div class="topbar-title">
          <span class="topbar-eyebrow">后台管理</span>
          <strong>{{ route.meta?.title || '控制台' }}</strong>
        </div>
        <div class="topbar-account">
          <span class="user-chip">
            <span class="role-tag">{{ roleLabel }}</span>
            {{ store.username || '管理员' }}
          </span>
          <el-button link type="primary" @click="handleLogout">退出登录</el-button>
        </div>
      </header>

      <main class="admin-content">
        <router-view />
      </main>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useAdminStore, MODULES } from '../stores/admin'

const route = useRoute()
const router = useRouter()
const store = useAdminStore()

const visibleModules = computed(() => MODULES.filter((m) => store.can(m.key)))
const roleLabel = computed(() => ({ admin: '超级管理员', teacher: '助教', sales: '营销客服' })[store.role] || store.role)

async function handleLogout() {
  try {
    await ElMessageBox.confirm('确认退出后台管理？', '提示', { type: 'warning' })
  } catch {
    return
  }
  await store.logout()
  ElMessage.success('已退出登录')
  router.replace({ name: 'AdminLogin' })
}
</script>

<style scoped>
.admin-layout {
  display: grid;
  grid-template-columns: 216px minmax(0, 1fr);
  min-height: 100vh;
}
.admin-sidebar {
  display: flex;
  flex-direction: column;
  background: #1f2430;
  color: #fff;
}
.sidebar-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 61px;
  padding: 0 18px;
  font-size: 15px;
  font-weight: 600;
  border-bottom: 1px solid #ffffff14;
}
.brand-mark {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 8px;
  background: #2f6feb;
  font-size: 15px;
}
.sidebar-menu {
  flex: 1;
  border: none;
}
.sidebar-menu :deep(.el-menu-item.is-active) {
  background: #324467;
  box-shadow: inset 3px 0 #87baff;
}
.sidebar-foot {
  padding: 16px 18px;
  color: #a8b2c6;
  font-size: 12px;
  border-top: 1px solid #ffffff14;
}
.admin-main {
  display: flex;
  flex-direction: column;
  min-width: 0;
  background: #f4f5f7;
}
.admin-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 61px;
  padding: 0 28px;
  background: #fff;
  border-bottom: 1px solid #e6e8eb;
}
.topbar-title {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.topbar-title strong {
  font-size: 16px;
}
.topbar-eyebrow {
  color: #68758a;
  font-size: 11px;
  letter-spacing: .08em;
}
.topbar-account {
  display: flex;
  align-items: center;
  gap: 12px;
}
.user-chip {
  color: #3c414b;
  font-size: 13px;
}
.role-tag {
  display: inline-block;
  margin-right: 8px;
  padding: 2px 8px;
  border-radius: 10px;
  background: #eef3ff;
  color: #2f6feb;
  font-size: 11px;
}
.admin-content {
  flex: 1;
  padding: 24px 28px 40px;
  overflow: auto;
}
@media (max-width: 760px) {
  .admin-layout { grid-template-columns: minmax(0, 1fr); }
  .admin-layout { grid-template-rows: auto 1fr; }
  .admin-sidebar { min-width: 0; padding-top: env(safe-area-inset-top); }
  .sidebar-brand, .sidebar-foot { display: none; }
  .sidebar-menu { display: flex; overflow-x: auto; padding-inline: env(safe-area-inset-left) env(safe-area-inset-right); }
  .sidebar-menu :deep(.el-menu-item) { height: 48px; padding: 0 14px; flex: none; }
  .sidebar-menu :deep(.el-menu-item.is-active) { box-shadow: inset 0 -3px #87baff; }
  .admin-topbar, .admin-content { padding-inline: max(16px, env(safe-area-inset-left)) max(16px, env(safe-area-inset-right)); }
  .admin-topbar { height: auto; min-height: 60px; gap: 8px; flex-wrap: wrap; padding-block: 8px; }
  .topbar-account { min-width: 0; overflow-wrap: anywhere; }
  .admin-content { padding-block: 16px calc(24px + env(safe-area-inset-bottom)); }
}
</style>
