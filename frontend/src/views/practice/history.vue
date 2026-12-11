<template>
  <div>
    <site-header />
    <main class="history-page">
      <header class="yj-heading">
        <div>
          <p class="eyebrow">个人学习空间 · 记录</p>
          <h1>练习记录</h1>
          <p class="subtitle">仅展示已提交的练习与考试</p>
        </div>
        <div class="actions">
          <el-select v-model="sessionType" placeholder="全部类型" clearable style="width: 160px" @change="fetchHistory">
            <el-option label="自主练习" value="practice" />
            <el-option label="章节考试" value="chapter_exam" />
          </el-select>
          <el-button @click="router.push('/my-courses')">返回我的课程</el-button>
        </div>
      </header>

      <section v-loading="loading" class="panel">
        <div v-if="items.length" class="record-list">
          <article v-for="item in items" :key="item.practiceId" class="record-item">
            <div class="record-main">
              <el-tag size="small" :type="item.sessionType === 'chapter_exam' ? 'warning' : 'primary'">
                {{ item.sessionType === 'chapter_exam' ? '章节考试' : '自主练习' }}
              </el-tag>
              <h2>{{ item.courseTitle }}</h2>
              <p class="record-meta">提交于 {{ formatTime(item.submittedAt) }}</p>
            </div>
            <div class="record-score">
              <strong>{{ item.totalScore }}</strong><span> / {{ item.fullScore }} 分</span>
            </div>
            <el-button type="primary" link @click="openDetail(item)">查看回顾</el-button>
          </article>
        </div>
        <div v-else-if="!loading" class="empty">
          <p>暂无记录，先去完成一次练习吧</p>
          <el-button type="primary" @click="router.push('/practice')">开始练习</el-button>
        </div>
      </section>
    </main>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import SiteHeader from '@/components/SiteHeader.vue'
import { getPracticeHistory } from '@/api/practice'

const router = useRouter()
const sessionType = ref('')
const items = ref([])
const loading = ref(false)

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { hour12: false })
}

function openDetail(item) {
  router.push({
    name: item.sessionType === 'chapter_exam' ? 'ExamResult' : 'PracticeResult',
    params: { practiceId: item.practiceId }
  })
}

async function fetchHistory() {
  loading.value = true
  try {
    const res = await getPracticeHistory(sessionType.value || undefined)
    items.value = res.data?.sessions || []
  } catch (err) {
    ElMessage.error(err.message || '记录加载失败')
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  fetchHistory()
})
</script>

<style scoped>
.history-page {
  background: var(--claude-bg); max-width: 900px; min-height: calc(100vh - 61px);
  margin: 0 auto; padding: 40px 32px 64px; color: var(--claude-ink);
}
.yj-heading {
  display: flex; align-items: flex-end; justify-content: space-between; gap: 16px;
  margin-bottom: 20px; padding: 28px 30px;
  border: 1px solid var(--claude-border); border-radius: 8px; background: var(--claude-surface);
}
.eyebrow { margin: 0 0 10px; color: var(--claude-accent); font-size: 13px; font-weight: 600; letter-spacing: .08em; }
h1 { margin: 0; font-size: clamp(26px, 4vw, 36px); }
.subtitle { color: var(--claude-muted); line-height: 1.6; font-size: 14px; }
.actions { display: flex; gap: 10px; }
.actions .el-button { margin: 0; }
.panel { padding: 22px 24px; background: var(--claude-card); border: 1px solid var(--claude-border); border-radius: 8px; }
.record-list { display: grid; gap: 12px; }
.record-item {
  display: flex; align-items: center; gap: 20px; padding: 16px;
  border: 1px solid var(--claude-border); border-radius: 6px;
}
.record-main { flex: 1; min-width: 0; }
.record-main h2 { margin: 8px 0 4px; font-size: 16px; }
.record-meta { margin: 0; color: var(--claude-muted); font-size: 13px; }
.record-score { white-space: nowrap; font-variant-numeric: tabular-nums; }
.record-score strong { font-size: 20px; }
.record-score span { color: var(--claude-muted); font-size: 13px; }
.empty { padding: 36px 20px; text-align: center; color: var(--claude-muted); }
@media (max-width: 640px) {
  .history-page { padding: 24px 16px 48px; }
  .yj-heading { align-items: flex-start; flex-direction: column; padding: 22px 20px; }
  .record-item { flex-wrap: wrap; gap: 10px; }
}
</style>
