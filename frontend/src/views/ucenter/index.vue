<template>
  <div>
    <site-header />
    <main class="ucenter-page">
      <p class="eyebrow">个人学习档案</p>
      <h1>个人中心</h1>
      <div v-if="errorMessage" class="profile-feedback">
        <p role="alert">{{ errorMessage }}</p>
        <el-button size="small" @click="refreshInfo">重新加载</el-button>
      </div>
      <template v-if="userInfo">
        <section class="profile-card" aria-label="个人资料">
          <div class="profile-identity">
            <img
              v-if="userInfo.avatar && userInfo.avatar !== failedAvatar"
              class="avatar"
              :src="userInfo.avatar"
              alt=""
              @error="failedAvatar = userInfo.avatar"
            >
            <span v-else class="avatar avatar-fallback" aria-hidden="true">{{ initial }}</span>
            <div class="identity-text">
              <div class="identity-heading">
                <h2>{{ userInfo.nickname || '未设置昵称' }}</h2>
                <span class="yj-pill" :class="userInfo.isVip ? 'yj-pill--teal' : 'yj-pill--muted'">
                  {{ userInfo.isVip ? 'VIP 会员' : '普通学员' }}
                </span>
              </div>
              <div class="identity-meta">
                <span>手机号：{{ userInfo.mobile || '未绑定' }}</span>
                <span>账号 ID：{{ userInfo.id || '-' }}</span>
              </div>
            </div>
          </div>
          <div class="actions">
            <el-button :icon="Refresh" :loading="loading" :disabled="loggingOut" @click="refreshInfo">刷新信息</el-button>
            <el-button type="primary" @click="router.push('/my-courses')">我的课程</el-button>
            <el-button :disabled="loading" :loading="loggingOut" @click="handleLogout">退出登录</el-button>
          </div>
        </section>

        <dl class="metrics" aria-label="学习与活动">
          <div v-for="metric in metrics" :key="metric.label" class="metric">
            <dt>{{ metric.label }}</dt>
            <dd><strong>{{ metric.value || 0 }}</strong> {{ metric.unit }}</dd>
          </div>
        </dl>

        <section class="account-card" aria-labelledby="account-heading">
          <h2 id="account-heading">账号基本信息</h2>
          <dl class="account-details">
            <div v-for="field in accountFields" :key="field.label" class="account-field">
              <dt>{{ field.label }}</dt>
              <dd>{{ field.value }}</dd>
            </div>
          </dl>
          <footer class="actions account-actions">
            <el-button link @click="showUnavailable">编辑资料</el-button>
            <el-button link @click="showUnavailable">修改密码</el-button>
            <el-button link @click="showUnavailable">学情分析</el-button>
          </footer>
        </section>
      </template>
      <div
        v-else-if="loading"
        v-loading="loading"
        class="profile-loading"
        aria-busy="true"
        aria-label="正在加载个人信息"
      />
    </main>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import SiteHeader from '@/components/SiteHeader.vue'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()

const loading = ref(false)
const loggingOut = ref(false)
const errorMessage = ref('')
const failedAvatar = ref('')

const userInfo = computed(() => userStore.userInfo)
const initial = computed(() => Array.from((userInfo.value?.nickname || '').trim())[0] || '学')

const metrics = computed(() => {
  const info = userInfo.value || {}
  return [
    { label: '累计登录', value: info.loginTimes, unit: '次' },
    { label: '今日学习', value: info.dayStudyTime, unit: '分钟' },
    { label: '本周学习', value: info.weekStudyTime, unit: '分钟' },
    { label: '本月学习', value: info.monthStudyTime, unit: '分钟' }
  ]
})

const accountFields = computed(() => {
  const info = userInfo.value || {}
  return [
    { label: '用户昵称', value: info.nickname || '未设置' },
    { label: '绑定手机号', value: info.mobile || '未绑定' },
    { label: '注册日期', value: info.gmtCreate || '-' },
    { label: '最近登录', value: info.lastLoginTime || '-' },
    { label: '所属学校', value: info.school || '未填写' },
    { label: '个人签名', value: info.sign || '暂无签名' },
    { label: '季度学习时长', value: `${info.quarterStudyTime || 0} 分钟` },
    { label: '账号状态', value: info.isDisabled ? '已停用' : '正常' }
  ]
})

async function refreshInfo() {
  if (loading.value || loggingOut.value) return
  loading.value = true
  errorMessage.value = ''
  try {
    await userStore.fetchUserInfo()
    failedAvatar.value = ''
  } catch {
    errorMessage.value = '个人信息加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

async function handleLogout() {
  if (loading.value || loggingOut.value) return
  loggingOut.value = true
  try {
    await userStore.logout()
    ElMessage.success('已退出登录')
    router.replace('/login')
  } finally {
    loggingOut.value = false
  }
}

function showUnavailable() {
  ElMessage.info('当前功能暂未接入对应接口，敬请期待')
}

onMounted(() => {
  refreshInfo()
})
</script>

<style scoped>
.ucenter-page {
  background: var(--claude-bg);
  max-width: 1200px;
  min-height: calc(100vh - 61px);
  margin: 0 auto;
  padding: 40px 40px 64px;
  color: var(--claude-ink);
}
.eyebrow { margin: 0 0 10px; color: var(--claude-accent); font-size: 13px; font-weight: 600; letter-spacing: .08em; }
h1 { margin: 0 0 24px; font-size: clamp(30px, 4vw, 42px); line-height: 1.2; }
.profile-card {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 24px;
  background: var(--claude-surface);
  border: 1px solid var(--claude-border);
  border-radius: 8px;
}
.profile-identity { display: flex; align-items: center; gap: 16px; min-width: 0; }
.avatar { width: 72px; height: 72px; flex: none; border-radius: 50%; object-fit: cover; }
.avatar-fallback { display: grid; place-items: center; background: var(--claude-avatar); color: var(--claude-bg); font-size: 26px; }
.identity-text { min-width: 0; }
.identity-heading, .identity-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px; }
.identity-heading h2 { font-family: var(--claude-serif); margin: 0; font-size: 24px; overflow-wrap: anywhere; }
.identity-meta { margin-top: 8px; color: var(--claude-muted); font-size: 13px; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.actions { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
.actions .el-button { margin: 0; }
.metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; margin: 20px 0 26px; }
.metric { padding: 18px 20px; background: var(--claude-card); border: 1px solid var(--claude-border); border-radius: 8px; }
.metric dt, .metric dd { font-size: 13px; color: var(--claude-muted); }
.metric dd { margin: 6px 0 0; font-variant-numeric: tabular-nums; }
.metric strong { color: var(--claude-ink); font-size: 28px; font-weight: 600; }
.account-card, .profile-feedback, .profile-loading { background: var(--claude-card); border: 1px solid var(--claude-border); border-radius: 8px; }
.account-card h2 { margin: 0; padding: 20px 24px; border-bottom: 1px solid var(--claude-border); font-size: 18px; }
.account-details { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 24px; margin: 0; padding: 0 24px; }
.account-field { display: grid; grid-template-columns: 90px minmax(0, 1fr); gap: 10px; padding: 16px 0; border-bottom: 1px solid var(--claude-border); }
.account-field dt, .account-field dd { font-size: 14px; line-height: 1.5; }
.account-field dt { color: var(--claude-muted); }
.account-field dd { margin: 0; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.account-actions { padding: 6px 24px; gap: 22px; }
.account-actions .el-button { color: var(--claude-accent); }
.account-actions .el-button:not(.is-disabled):hover,
.account-actions .el-button:not(.is-disabled):focus { color: var(--claude-accent-hover); }
.profile-feedback { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; padding: 12px 20px; margin-bottom: 16px; }
.profile-feedback p { color: var(--claude-muted); }
.profile-loading { min-height: 160px; }
@media (max-width: 760px) {
  .ucenter-page { padding: 24px 20px 48px; }
  .profile-card { padding: 18px; }
  .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .account-details { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 480px) {
  .profile-card .el-button { padding-right: 10px; padding-left: 10px; }
}
</style>
