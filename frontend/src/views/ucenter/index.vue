<template>
  <div>
    <site-header />
    <main class="ucenter-page">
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
        </section>

        <div class="metrics-wrap">
          <dl v-loading="studyLoading" class="metrics" aria-label="学习与活动">
            <div v-for="metric in metrics" :key="metric.label" class="metric">
              <dt>{{ metric.label }}</dt>
              <dd>
                <strong>{{ metric.value }}</strong>
                <template v-if="metric.unit"> {{ metric.unit }}</template>
              </dd>
            </div>
          </dl>
          <div v-if="studyError" class="study-retry-bar">
            <span>学习时长加载失败</span>
            <el-button link type="primary" size="small" @click="refreshStudySummary">重试</el-button>
          </div>
        </div>

        <section class="tools-section" aria-labelledby="tools-heading">
          <h2 id="tools-heading">学习工具</h2>
          <div class="tools-grid">
            <button
              v-for="tool in learningTools"
              :key="tool.path"
              type="button"
              class="tool-card"
              @click="router.push(tool.path)"
            >
              <span class="tool-icon" aria-hidden="true">
                <el-icon><component :is="tool.icon" /></el-icon>
              </span>
              <span class="tool-body">
                <strong>{{ tool.label }}</strong>
                <small>{{ tool.desc }}</small>
              </span>
              <el-icon class="tool-arrow" aria-hidden="true"><ArrowRight /></el-icon>
            </button>
          </div>
        </section>

        <section class="account-card" aria-labelledby="account-heading">
          <h2 id="account-heading">账号基本信息</h2>
          <dl class="account-details">
            <div v-for="field in accountFields" :key="field.label" class="account-field">
              <dt>{{ field.label }}</dt>
              <dd>{{ field.value }}</dd>
            </div>
          </dl>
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
import { ArrowRight, Clock, DataAnalysis, DocumentChecked, EditPen } from '@element-plus/icons-vue'
import SiteHeader from '@/components/SiteHeader.vue'
import { getStudySummary } from '@/api/video'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()

const learningTools = [
  { label: '自主练习', desc: '按知识点自由组卷刷题', path: '/practice', icon: EditPen },
  { label: '章节考试', desc: '阶段综合测评与 AI 批改', path: '/exam', icon: DocumentChecked },
  { label: '练习记录', desc: '回顾历史作答与题目解析', path: '/practice/history', icon: Clock },
  { label: '学情看板', desc: '查看掌握度与薄弱点分析', path: '/analytics', icon: DataAnalysis }
]

const loading = ref(false)
const errorMessage = ref('')
const failedAvatar = ref('')
const studyLoading = ref(false)
const studyError = ref(false)
const studySummary = ref(null)

const userInfo = computed(() => userStore.userInfo)
const initial = computed(() => Array.from((userInfo.value?.nickname || '').trim())[0] || '学')

function formatStudyMetric(seconds) {
  if (studyError.value || seconds === null || seconds === undefined) {
    return { value: '—', unit: '' }
  }
  const sec = Number(seconds)
  if (!Number.isFinite(sec) || sec <= 0) {
    return { value: '0', unit: '分钟' }
  }
  if (sec < 60) {
    return { value: '不足 1 分钟', unit: '' }
  }
  return { value: String(Math.floor(sec / 60)), unit: '分钟' }
}

function formatQuarterStudy(seconds) {
  if (studyError.value || seconds === null || seconds === undefined) {
    return '—'
  }
  const sec = Number(seconds)
  if (!Number.isFinite(sec) || sec <= 0) {
    return '0 分钟'
  }
  if (sec < 60) {
    return '不足 1 分钟'
  }
  return `${Math.floor(sec / 60)} 分钟`
}

const metrics = computed(() => {
  const info = userInfo.value || {}
  const summary = studySummary.value
  return [
    { label: '累计登录', value: String(info.loginTimes || 0), unit: '次' },
    { label: '今日学习', ...formatStudyMetric(summary?.todaySeconds) },
    { label: '本周学习', ...formatStudyMetric(summary?.weekSeconds) },
    { label: '本月学习', ...formatStudyMetric(summary?.monthSeconds) }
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
    { label: '季度学习时长', value: formatQuarterStudy(studySummary.value?.quarterSeconds) },
    { label: '账号状态', value: info.isDisabled ? '已停用' : '正常' }
  ]
})

async function refreshStudySummary() {
  if (studyLoading.value) return
  studyLoading.value = true
  studyError.value = false
  try {
    const res = await getStudySummary()
    studySummary.value = res?.data || null
  } catch {
    studySummary.value = null
    studyError.value = true
  } finally {
    studyLoading.value = false
  }
}

async function refreshInfo() {
  if (loading.value) return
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

onMounted(() => {
  refreshInfo()
  refreshStudySummary()
})
</script>

<style scoped>
.ucenter-page {
  background: var(--claude-bg);
  width: min(92vw, 1480px);
  min-height: calc(100vh - 61px);
  margin: 0 auto;
  padding: 52px 0 84px;
  color: var(--claude-ink);
}
.eyebrow { margin: 0 0 10px; color: var(--claude-muted); font-size: 12px; font-weight: 500; letter-spacing: .12em; }
h1 { margin: 0 0 32px; font-size: clamp(32px, 3.4vw, 44px); font-weight: 400; line-height: 1.2; letter-spacing: -.02em; }
.profile-card {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 28px 32px;
  background: var(--claude-surface);
  border: 1px solid var(--claude-border);
  border-radius: 12px;
}
.profile-identity { display: flex; align-items: center; gap: 20px; min-width: 0; }
.avatar { width: 72px; height: 72px; flex: none; border-radius: 50%; object-fit: cover; }
.avatar-fallback { display: grid; place-items: center; background: var(--claude-avatar); color: var(--claude-bg); font-size: 26px; }
.identity-text { min-width: 0; }
.identity-heading, .identity-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 14px; }
.identity-heading h2 { font-family: var(--claude-sans); font-weight: 500; margin: 0; font-size: 22px; overflow-wrap: anywhere; }
.identity-meta { margin-top: 8px; color: var(--claude-muted); font-size: 13px; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.metrics-wrap {
  margin: 28px 0 36px;
}
.metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0;
  margin: 0;
  border-top: 1px solid var(--claude-border);
  border-bottom: 1px solid var(--claude-border);
}
.study-retry-bar {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 8px;
  font-size: 12px;
  color: var(--claude-muted);
}
.metric {
  min-width: 0;
  overflow-wrap: anywhere;
  padding: 24px 24px;
  background: transparent;
  border: none;
  border-radius: 0;
}
.metric + .metric { border-left: 1px solid var(--claude-border); }
.metric dt, .metric dd { font-size: 13px; color: var(--claude-muted); }
.metric dd { margin: 8px 0 0; font-variant-numeric: tabular-nums; }
.metric strong { color: var(--claude-ink); font-size: clamp(22px, 3vw, 28px); font-weight: 500; }
.tools-section { margin: 0 0 36px; }
.tools-section h2 { margin: 0 0 16px; font-size: 16px; font-weight: 500; color: var(--claude-ink); }
.tools-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
}
.tool-card, .profile-card, .account-card { box-shadow: var(--surface-shadow); }
.tool-card {
  display: flex;
  align-items: center;
  gap: 14px;
  width: 100%;
  padding: 20px 20px;
  text-align: left;
  font: inherit;
  color: inherit;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 12px;
  cursor: pointer;
  transition: border-color 0.2s ease, transform 0.2s ease, box-shadow 0.2s ease;
}
.tool-card:hover,
.tool-card:focus-visible {
  border-color: var(--claude-ink);
  transform: translateY(-2px);
  box-shadow: 0 8px 20px rgb(15 23 42 / 6%);
  outline: none;
}
.tool-icon {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  flex: none;
  border-radius: 10px;
  background: var(--claude-surface);
  color: var(--claude-ink);
  font-size: 18px;
}
.tool-body { display: flex; flex-direction: column; gap: 4px; min-width: 0; flex: 1; }
.tool-body strong { font-size: 15px; font-weight: 500; color: var(--claude-ink); }
.tool-body small { font-size: 12px; color: var(--claude-muted); line-height: 1.4; }
.tool-arrow { flex: none; color: var(--claude-muted); font-size: 14px; transition: transform 0.2s ease, color 0.2s ease; }
.tool-card:hover .tool-arrow { transform: translateX(2px); color: var(--claude-ink); }
.account-card, .profile-feedback, .profile-loading { background: var(--claude-card); border: 1px solid var(--claude-border); border-radius: 12px; }
.account-card h2 { margin: 0; padding: 22px 28px; border-bottom: 1px solid var(--claude-border); font-size: 16px; font-weight: 500; }
.account-details { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 40px; margin: 0; padding: 6px 28px 12px; }
.account-field { display: grid; grid-template-columns: 100px minmax(0, 1fr); gap: 12px; padding: 18px 0; border-bottom: 1px solid var(--claude-border); }
.account-field:nth-last-child(-n+2) { border-bottom: none; }
.account-field dt, .account-field dd { font-size: 14px; line-height: 1.5; }
.account-field dt { color: var(--claude-muted); }
.account-field dd { margin: 0; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.profile-feedback { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; padding: 12px 20px; margin-bottom: 16px; }
.profile-feedback p { color: var(--claude-muted); }
.profile-loading { min-height: 160px; }
@media (max-width: 1080px) {
  .tools-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 760px) {
  .ucenter-page { width: calc(100% - 24px); padding: 24px 0 48px; }
  .profile-card { padding: 18px 16px; }
  .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .metric + .metric { border-left: none; }
  .tools-grid { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .tool-card { padding: 16px; }
  .account-details { grid-template-columns: minmax(0, 1fr); padding: 4px 16px 10px; }
  .account-field { grid-template-columns: 84px minmax(0, 1fr); padding: 14px 0; }
  .account-field:nth-last-child(-n+2) { border-bottom: 1px solid var(--claude-border); }
  .account-field:last-child { border-bottom: none; }
}
</style>
