<template>
  <div class="login-page">
    <router-link class="back-home" to="/">
      <el-icon><Back /></el-icon> 返回首页
    </router-link>
    <div class="login-brand">
      <span>星枢学院 · NexusAI</span>
      <h1>连接进阶的每一步</h1>
      <p>所有课程 · 我的学习 · 个人中心</p>
    </div>

    <div class="login-panel">
      <div class="login-card">
        <h2>欢迎登录</h2>
        <p class="muted">使用手机号与密码登录，同步你的已购课程与学习档案</p>
        <el-form :model="form" label-position="top" size="large" @submit.prevent="submit">
          <el-form-item label="手机号" for="login-mobile" :error="errors.mobile">
            <el-input
              id="login-mobile"
              v-model.trim="form.mobile"
              autocomplete="username"
              inputmode="tel"
              maxlength="20"
              placeholder="请输入手机号"
              @input="delete errors.mobile"
            />
          </el-form-item>
          <el-form-item label="密码" for="login-password" :error="errors.password">
            <el-input
              id="login-password"
              v-model="form.password"
              type="password"
              show-password
              autocomplete="current-password"
              placeholder="请输入密码"
              @input="delete errors.password"
            />
          </el-form-item>
          <p v-if="submitError" class="submit-error" role="alert">{{ submitError }}</p>
          <el-button type="primary" native-type="submit" :loading="loading" class="login-submit">登录</el-button>
        </el-form>
      </div>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Back } from '@element-plus/icons-vue'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const errors = reactive({})
const form = reactive({ mobile: '', password: '' })
const loading = ref(false)
const submitError = ref('')

async function submit() {
  if (loading.value) return

  const mobile = form.mobile
  const password = form.password
  errors.mobile = mobile ? '' : '请输入手机号'
  errors.password = password ? '' : '请输入密码'
  submitError.value = ''
  if (!mobile || !password) return

  loading.value = true
  try {
    await userStore.login({ mobile, password })
  } catch (error) {
    submitError.value = error.message
    return
  } finally {
    loading.value = false
  }

  form.password = ''
  ElMessage.success('登录成功')
  router.replace(route.query.redirect || '/my-courses')
}
</script>

<style scoped>
.login-page {
  min-height: 100vh;
  min-height: 100dvh;
  display: grid;
  grid-template-columns: 60% 40%;
  background: var(--claude-bg);
  position: relative;
}

.login-brand {
  min-height: 100vh;
  min-height: 100dvh;
  background: linear-gradient(90deg, rgba(17, 19, 23, .48), rgba(17, 19, 23, .16)), url('@/assets/portal/login-studio.jpg') center / cover;
  color: var(--claude-card);
  display: flex;
  flex-direction: column;
  justify-content: flex-start;
  padding: max(36px, env(safe-area-inset-top)) 7% 36px max(7%, env(safe-area-inset-left));
}

.login-brand > span {
  font-family: var(--claude-sans);
  font-size: 22px;
  font-weight: 500;
  letter-spacing: 3px;
}

.login-brand h1 {
  margin: auto 0 24px;
  font-size: clamp(32px, 3vw, 48px);
  font-weight: 400;
  line-height: 1.45;
  letter-spacing: .04em;
}

.login-brand p {
  margin: 0 0 8vh;
  font-size: 16px;
  font-weight: 400;
  letter-spacing: 1.5px;
  line-height: 1.9;
  opacity: 0.88;
}

.back-home {
  position: absolute;
  top: 32px;
  right: 40px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--claude-muted);
  font-size: 14px;
  z-index: 2;
  transition: color 0.2s ease;
}

.back-home:hover {
  color: var(--claude-ink);
}

.login-panel {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 64px 48px;
}

.login-card {
  width: min(420px, 100%);
}

.login-card h2 {
  font-family: var(--claude-sans);
  color: var(--claude-ink);
  font-size: 36px;
  font-weight: 500;
  margin: 0 0 14px;
  letter-spacing: -0.02em;
}

.muted {
  color: var(--claude-muted);
  font-size: 15px;
  line-height: 1.75;
  margin: 0 0 40px;
}

.login-card :deep(.el-form-item) {
  margin-bottom: 24px;
}

.login-card :deep(.el-form-item__label) {
  padding-bottom: 8px;
  font-size: 14px;
  font-weight: 500;
  color: var(--claude-ink);
}

.login-card :deep(.el-input__wrapper) {
  padding: 6px 16px;
  border-radius: 10px;
}

.login-card :deep(.el-input__inner) {
  height: 36px;
  font-size: 15px;
}

.submit-error {
  margin: 0 0 18px;
  color: #dc2626;
  font-size: 14px;
  line-height: 1.6;
}

.login-submit {
  width: 100%;
  margin-top: 12px;
  height: 50px;
  font-size: 16px;
  letter-spacing: 3px;
}

@media (min-width: 801px) and (prefers-reduced-motion: no-preference) {
  .login-card {
    animation: form-appear .32s cubic-bezier(0.22, 1, 0.36, 1);
  }

  @keyframes form-appear {
    from {
      opacity: 0;
      transform: translateY(8px);
    }

    to {
      opacity: 1;
      transform: none;
    }
  }
}

@media (max-width: 1000px) {
  .login-page {
    grid-template-columns: 52% 48%;
  }

  .login-panel {
    padding: 48px 32px;
  }
}

@media (max-width: 720px) {
  .login-page {
    display: block;
  }

  .login-brand {
    min-height: 240px;
    padding: calc(28px + env(safe-area-inset-top)) 24px 28px;
    background-position: center 45%;
  }

  .login-brand > span {
    font-size: 19px;
  }

  .login-brand h1 {
    margin: 48px 0 10px;
    font-size: 28px;
  }

  .login-brand p {
    margin-bottom: 0;
    font-size: 14px;
  }

  .back-home {
    color: var(--claude-card);
    top: calc(28px + env(safe-area-inset-top));
    right: 24px;
  }

  .login-panel {
    padding: 40px 24px max(32px, env(safe-area-inset-bottom));
  }

  .login-card h2 {
    font-size: 30px;
  }

  .muted {
    margin-bottom: 28px;
  }
}

@media (max-width: 720px) and (max-height: 760px) {
  .login-brand { min-height: clamp(150px, 28svh, 212px); padding-block: calc(20px + env(safe-area-inset-top)) 14px; }
  .back-home { top: calc(22px + env(safe-area-inset-top)); color: white; text-shadow: 0 1px 4px #162530; }
  .login-brand h1 { margin-top: 30px; }
  .login-panel { padding-block: 24px max(20px, env(safe-area-inset-bottom)); }
  .muted { margin-bottom: 18px; }
  .login-submit { margin-top: 0; }
}
@media (max-width: 720px) and (max-height: 620px) {
  .login-brand h1 { margin-top: 20px; font-size: 24px; }
  .login-panel { padding-top: 16px; }
  .login-card :deep(.el-form-item) { margin-bottom: 18px; }
  .login-card :deep(.el-form-item__label) { padding-bottom: 0; }
}
@media (min-width: 721px) and (max-height: 610px), (orientation: landscape) and (max-height: 480px) {
  .login-page { display: grid; grid-template-columns: 48% 52%; }
  .login-brand { min-height: 100dvh; padding-left: max(6%, env(safe-area-inset-left)); }
  .login-brand h1 { margin-top: auto; font-size: clamp(22px, 3vw, 32px); }
  .login-panel { padding: 42px max(24px, env(safe-area-inset-right)) 14px 24px; }
  .login-card h2 { margin-bottom: 6px; font-size: 26px; }
  .login-card :deep(.el-form-item) { margin-bottom: 18px; }
  .login-card :deep(.el-form-item__label) { padding: 0; margin-bottom: 4px; }
  .login-card :deep(.el-input__wrapper) { padding-block: 3px; }
  .muted { margin-bottom: 14px; font-size: 14px; line-height: 1.5; }
  .back-home { top: 14px; text-shadow: none; right: max(24px, env(safe-area-inset-right)); color: var(--claude-muted); }
  .login-submit { height: 44px; margin-top: 0; }
}
@media (orientation: landscape) and (max-height: 360px) {
  .login-panel { padding-block: 10px; }
  .login-card h2 { font-size: 22px; }
  .muted { margin-bottom: 6px; font-size: 13px; }
  .login-card :deep(.el-input__wrapper) { padding-block: 0; }
  .login-card :deep(.el-form-item__label) { margin-bottom: 2px; }
}
</style>
