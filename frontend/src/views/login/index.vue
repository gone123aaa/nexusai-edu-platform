<template>
  <div class="login-page">
    <router-link class="back-home" to="/">
      <el-icon><Back /></el-icon> 返回首页
    </router-link>
    <div class="login-brand">
      <span>码帮主学院</span>
      <h1>连接进阶的每一步</h1>
      <p>所有课程 · 我的学习 · 个人中心</p>
    </div>

    <el-card class="login-card">
      <p class="eyebrow">码帮主学院 · 账号登录</p>
      <h2>欢迎登录</h2>
      <p class="muted">使用手机号与密码登录，同步你的已购课程与学习档案</p>
      <el-form :model="form" label-width="64px" label-position="left" @submit.prevent="submit">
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
        <p v-if="submitError" class="muted" role="alert">{{ submitError }}</p>
        <el-button type="primary" native-type="submit" :loading="loading" class="login-submit">登录</el-button>
      </el-form>
      <div class="login-helpers">
        <el-button link @click="showAccountHelp">忘记密码？</el-button>
        <el-button link @click="showAccountHelp">注册新账号</el-button>
      </div>
    </el-card>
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

function showAccountHelp() {
  ElMessage.info('该功能暂未接入接口，请使用已有账号登录')
}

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
.login-page { min-height: 100vh; min-height: 100dvh; display: grid; grid-template-columns: 62% 38%; background: var(--claude-bg); position: relative; }
.login-brand { min-height: 100vh; min-height: 100dvh; background: linear-gradient(90deg, rgba(36, 22, 16, .42), rgba(36, 22, 16, .14)), url('@/assets/portal/login-studio.jpg') center / cover; color: var(--claude-card); display: flex; flex-direction: column; justify-content: flex-start; padding: 32px 7%; }
.login-brand > span { font-family: var(--claude-serif); font-size: 27px; font-weight: 600; letter-spacing: 3px; }
.login-brand h1 { margin: auto 0 24px; font-size: clamp(30px, 3vw, 48px); font-weight: 400; line-height: 1.5; letter-spacing: .06em; }
.login-brand p { margin: 0 0 8vh; font-size: 17px; font-weight: 400; letter-spacing: 1px; line-height: 1.9; }
.back-home { position: absolute; top: 32px; right: 36px; display: inline-flex; align-items: center; gap: 4px; color: var(--claude-muted); font-size: 13px; z-index: 2; }
.login-card { width: min(440px, 100%); align-self: start; margin-top: clamp(56px, 13vh, 148px); justify-self: center; border: 0; background: transparent; padding: 50px 30px 30px; box-shadow: none; }
.eyebrow { margin: 0 0 10px; color: var(--claude-accent); font-size: 13px; font-weight: 600; letter-spacing: .08em; }
.login-card h2 { font-family: var(--claude-serif); color: var(--claude-ink); font-size: 32px; font-weight: 500; margin: 0 0 12px; letter-spacing: 1px; }
.muted { color: var(--claude-muted); font-size: 14px; line-height: 1.9; margin: 0 0 34px; }
.login-submit { width: 100%; margin-top: 12px; height: 50px; letter-spacing: 2px; }
.login-helpers { display: flex; justify-content: space-between; gap: 12px; margin-top: 24px; padding-top: 12px; border-top: 1px solid var(--claude-border); }
.login-helpers .el-button { color: var(--claude-accent); font-size: 13px; }
.login-helpers .el-button:hover, .login-helpers .el-button:focus { color: var(--claude-accent-hover); }
.back-home:hover { color: var(--claude-ink); }
@media (min-width: 801px) and (prefers-reduced-motion: no-preference) {
  .login-card { animation: form-appear .32s ease-out; }
  @keyframes form-appear { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: none; } }
}
@media (max-width: 1000px) { .login-brand { padding: 30px 8%; } .login-brand h1 { font-size: 32px; } .login-card { padding: 48px 4px 24px; } }
@media (max-width: 680px) { .login-page { display: block; } .login-brand { min-height: 250px; padding: 24px; background-position: center 45%; } .login-brand > span { font-size: 21px; } .login-brand h1 { margin: 52px 0 10px; font-size: 27px; } .login-brand p { margin-bottom: 0; font-size: 13px; } .back-home { color: var(--claude-card); top: 28px; right: 24px; } .back-home:hover { background: var(--claude-bg); } .login-card { width: 100%; max-width: 460px; margin: auto; padding: 24px 12px 30px; } .login-card h2 { font-size: 27px; } .muted { margin-bottom: 24px; } }
</style>
