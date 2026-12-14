<template>
  <div class="admin-login">
    <div class="login-card">
      <div class="login-brand">
        <span class="brand-mark" aria-hidden="true">码</span>
        <div>
          <h1>码帮智后台管理</h1>
          <p>管理员 / 助教 / 营销客服统一入口</p>
        </div>
      </div>

      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        label-position="top"
        @submit.prevent="handleSubmit"
      >
        <el-form-item label="用户名" prop="username">
          <el-input
            v-model="form.username"
            placeholder="请输入用户名"
            autocomplete="username"
            size="large"
          />
        </el-form-item>
        <el-form-item label="密码" prop="password">
          <el-input
            v-model="form.password"
            type="password"
            placeholder="请输入密码"
            autocomplete="current-password"
            show-password
            size="large"
            @keyup.enter="handleSubmit"
          />
        </el-form-item>
        <el-alert
          v-if="errorMessage"
          :title="errorMessage"
          type="error"
          show-icon
          :closable="false"
          class="login-error"
        />
        <el-button
          type="primary"
          size="large"
          class="login-submit"
          :loading="loading"
          native-type="submit"
        >
          登录
        </el-button>
      </el-form>

      <p class="login-hint">账号由超级管理员分配，忘记密码请联系管理员重置。</p>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAdminStore } from '../stores/admin'

const router = useRouter()
const route = useRoute()
const store = useAdminStore()

const formRef = ref(null)
const loading = ref(false)
const errorMessage = ref('')
const form = reactive({ username: '', password: '' })

const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }]
}

async function handleSubmit() {
  if (!formRef.value) return
  let valid = false
  try {
    valid = await formRef.value.validate()
  } catch {
    valid = false
  }
  if (!valid) return

  loading.value = true
  errorMessage.value = ''
  try {
    await store.login(form.username.trim(), form.password)
    ElMessage.success('登录成功')
    router.replace(route.query.redirect || { name: 'AdminProfile' })
  } catch (err) {
    errorMessage.value = err?.message || '用户名或密码错误'
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.admin-login {
  min-height: 100vh;
  min-height: 100dvh;
  grid-template-columns: minmax(0, 1fr);
  display: grid;
  place-items: center;
  padding: max(20px, env(safe-area-inset-top)) max(16px, env(safe-area-inset-right)) max(20px, env(safe-area-inset-bottom)) max(16px, env(safe-area-inset-left));
  background: #f4f5f7;
}
.login-card {
  width: 100%;
  max-width: 484px;
  padding: clamp(22px, 4vh, 36px) clamp(18px, 5vw, 32px) 28px;
  background: #fff;
  border: 1px solid #e6e8eb;
  border-radius: 14px;
  box-shadow: 0 8px 30px rgb(31 30 28 / 6%);
}
.login-brand {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 28px;
}
.brand-mark {
  display: grid;
  place-items: center;
  width: 46px;
  height: 46px;
  flex: none;
  border-radius: 12px;
  background: #2f6feb;
  color: #fff;
  font-size: 22px;
  font-weight: 600;
}
.login-brand h1 {
  margin: 0;
  font-size: 20px;
  line-height: 1.3;
}
.login-brand p {
  margin: 4px 0 0;
  color: #697483;
  font-size: 12px;
}
.login-submit {
  width: 100%;
  margin-top: 6px;
}
.login-error {
  margin-bottom: 14px;
}
.login-hint {
  margin: 18px 0 0;
  color: #697483;
  font-size: 12px;
  text-align: center;
}
@media (max-height: 440px) {
  .admin-login { padding-block: max(8px, env(safe-area-inset-top)) max(8px, env(safe-area-inset-bottom)); }
  .login-card { padding-block: 12px; }
  .login-brand { margin-bottom: 12px; }
  .login-card :deep(.el-form-item__label) { margin-bottom: 4px; }
  .login-submit { margin-top: 0; }
  .login-hint { margin-top: 10px; }
}
</style>
