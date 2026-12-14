<template>
  <header
    class="site-header"
    :class="{ 'is-transparent': transparent, 'is-frosted': transparent && frosted }"
  >
    <div class="nav-wrap">
      <router-link class="brand" to="/">
        <img class="brand-logo" :src="brandLogo" alt="">
        <span>码帮主学院</span>
      </router-link>
      <nav class="main-nav" aria-label="主导航">
        <router-link
          v-for="link in links"
          :key="link.path"
          :to="link.path"
          :class="{ 'is-current': route.path === link.path }"
          :aria-current="route.path === link.path ? 'page' : null"
        >
          {{ link.title }}
        </router-link>
      </nav>
      <div class="nav-account">
        <template v-if="isLoggedIn">
          <router-link to="/ucenter" class="user-chip" aria-label="个人中心">
            <img
              v-if="avatar && avatar !== failedAvatar"
              class="avatar"
              :src="avatar"
              alt=""
              @error="failedAvatar = avatar"
            >
            <span v-else class="avatar avatar-fallback" aria-hidden="true">{{ initial }}</span>
            <span class="nickname">{{ name }}</span>
          </router-link>
          <el-button link class="logout-btn" @click="handleLogout">退出</el-button>
        </template>
        <router-link v-else class="login-link" to="/login">登录</router-link>
      </div>
    </div>
  </header>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import brandLogo from '@/assets/brand-logo.png'
import { useUserStore } from '@/stores/user'

defineProps({
  transparent: { type: Boolean, default: false },
  frosted: { type: Boolean, default: false }
})

const links = [
  { title: '首页', path: '/' },
  { title: '所有课程', path: '/courses' },
  { title: '我的课程', path: '/my-courses' },
  { title: '个人中心', path: '/ucenter' }
]

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const failedAvatar = ref('')

const isLoggedIn = computed(() => userStore.isLoggedIn)
const name = computed(() => userStore.name)
const avatar = computed(() => userStore.avatar)
const initial = computed(() => Array.from(name.value.trim())[0] || '学')

async function handleLogout() {
  await userStore.logout()
  ElMessage.success('已退出登录')
  if (route.meta?.requiresAuth) {
    router.push('/login')
  }
}
</script>

<style scoped>
.site-header {
  position: sticky;
  top: 0;
  padding-top: env(safe-area-inset-top);
  z-index: 20;
  color: var(--claude-ink);
  background: rgba(255, 255, 255, .88);
  -webkit-backdrop-filter: blur(16px) saturate(135%);
  backdrop-filter: blur(16px) saturate(135%);
  border-bottom: 1px solid var(--claude-border);
  transition: background-color .28s cubic-bezier(0.22, 1, 0.36, 1), color .28s ease, border-color .28s ease;
}

.site-header.is-transparent {
  position: fixed;
  inset: 0 0 auto;
  color: var(--claude-card);
  background: transparent;
  -webkit-backdrop-filter: none;
  backdrop-filter: none;
  border-color: #ffffff20;
}

.site-header.is-frosted {
  background: rgba(255, 255, 255, .90);
  -webkit-backdrop-filter: blur(18px);
  backdrop-filter: blur(18px);
  color: var(--claude-ink);
  border-color: var(--claude-border);
}

.nav-wrap {
  min-height: 60px;
  padding: 0 max(4%, env(safe-area-inset-right)) 0 max(4%, env(safe-area-inset-left));
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
  align-items: center;
  gap: 20px;
}

.brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-family: var(--claude-sans);
  justify-self: start;
  font-size: 19px;
  font-weight: 500;
  letter-spacing: 2.5px;
  white-space: nowrap;
}

.brand-logo {
  flex: none;
  width: 34px;
  height: 34px;
  object-fit: contain;
  display: block;
}

.main-nav {
  display: flex;
  align-self: stretch;
  gap: clamp(22px, 2.2vw, 34px);
  font-size: 13px;
  letter-spacing: .04em;
  white-space: nowrap;
}

.main-nav a {
  display: flex;
  align-items: center;
  justify-content: center;
  position: relative;
  color: var(--claude-muted);
  transition: color .2s ease;
}

.main-nav a::after {
  content: '';
  position: absolute;
  inset: auto 0 0;
  height: 2px;
  background: currentColor;
  transform: scaleX(0);
  transition: transform .22s ease;
}
.main-nav a:hover::after { transform: scaleX(.55); }
.main-nav a.is-current::after {
  transform: scaleX(1);
}

.main-nav .is-current {
  color: var(--claude-ink);
  font-weight: 500;
}

.is-transparent:not(.is-frosted) .main-nav a { color: var(--claude-card); opacity: .82; }
.is-transparent:not(.is-frosted) .main-nav a:hover,
.is-transparent:not(.is-frosted) .main-nav a:focus,
.is-transparent:not(.is-frosted) .main-nav .is-current { color: var(--claude-card); opacity: 1; }


.nav-account {
  min-width: 0;
  justify-self: end;
  display: flex;
  align-items: center;
  gap: 14px;
  font-size: 13px;
  white-space: nowrap;
}

.user-chip {
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 8px;
}

.avatar {
  flex: none;
  width: 26px;
  height: 26px;
  border-radius: 50%;
  object-fit: cover;
}

.avatar-fallback {
  display: grid;
  place-items: center;
  background: var(--claude-avatar);
  color: var(--claude-bg);
  font-weight: 500;
}

.nickname { overflow: hidden; text-overflow: ellipsis; }
.nav-account .logout-btn { color: inherit; padding: 8px 0; }
.brand:hover, .nav-account a:hover { color: var(--claude-ink); }
.main-nav a:hover, .main-nav a:focus,
.nav-account .logout-btn:hover, .nav-account .logout-btn:focus { color: var(--claude-accent); }
.main-nav a:not(.is-current):hover { border-color: currentColor; }
.is-transparent:not(.is-frosted) .brand:hover,
.is-transparent:not(.is-frosted) .nav-account a:hover,
.is-transparent:not(.is-frosted) .nav-account .logout-btn:hover,
.is-transparent:not(.is-frosted) .nav-account .logout-btn:focus { color: #ffffff; opacity: 1; }
.site-header.is-transparent:not(.is-frosted) .nav-account .logout-btn { color: rgba(255, 255, 255, .86); }
.site-header a:focus-visible, .site-header button:focus-visible { outline: 2px solid var(--claude-accent); outline-offset: 3px; }
.main-nav a:focus-visible { outline-offset: -4px; }

@media (max-width: 800px) {
  .nav-wrap {
    grid-template-columns: auto minmax(0, 1fr);
    grid-template-rows: 52px 40px;
    padding: 0 max(16px, env(safe-area-inset-right)) 0 max(16px, env(safe-area-inset-left));
    gap: 0 12px;
  }

  .main-nav {
    grid-column: 1 / -1;
    grid-row: 2;
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0;
    border-top: 1px solid var(--claude-border);
  }

  .main-nav a {
    min-height: 40px;
    font-size: 13px;
  }

  .is-transparent:not(.is-frosted) .main-nav { border-color: #ffffff24; }
  .nav-account { grid-column: 2; grid-row: 1; gap: 8px; }
  .nickname { max-width: 88px; }
}

@media (max-width: 480px) {
  .brand { font-size: 17px; letter-spacing: 1px; gap: 8px; }
  .brand-logo { width: 28px; height: 28px; }
  .nickname { max-width: 72px; }
}

@media (prefers-reduced-motion: reduce) {
  .site-header { transition: none; }
}
</style>
