<template>
  <div>
    <site-header />
    <main class="exam-page">
      <header class="yj-heading">
        <div>
          <p class="eyebrow">个人学习空间 · 章节考试</p>
          <h1>章节考试</h1>
          <p class="subtitle">按课程聚合内容重新出题（27 题），考试不复用历史题（全程 Fake 数据）</p>
        </div>
        <div class="actions">
          <el-button @click="router.push('/practice/history')">练习记录</el-button>
          <el-button @click="router.push('/my-courses')">返回我的课程</el-button>
        </div>
      </header>

      <section class="panel">
        <div class="field-row">
          <label class="field-label" for="exam-course-id">课程 ID</label>
          <el-input id="exam-course-id" v-model="courseId" placeholder="输入课程 ID" clearable />
        </div>
        <div class="field-row">
          <label class="field-label" for="exam-chapter-id">章节 ID</label>
          <el-input
            id="exam-chapter-id"
            v-model="chapterId"
            placeholder="选填，仅作记录"
            clearable
          />
        </div>
        <p class="hint">考试按课程聚合出题，章节 ID 选填；每日考试限额 1 次。</p>
        <ul class="exam-rules">
          <li>题型：20 道不定项 + 5 道论述 + 1 道代码填空 + 1 道场景分析</li>
          <li>每次重新出题，不复用历史题</li>
          <li>主观题由 AI 批改，异常时标记待人工复核</li>
        </ul>
        <div class="actions">
          <el-button type="primary" :loading="starting" @click="start">开始考试</el-button>
        </div>
      </section>
    </main>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import SiteHeader from '@/components/SiteHeader.vue'
import { startChapterExam } from '@/api/practice'

const route = useRoute()
const router = useRouter()
const courseId = ref(String(route.query.courseId || '1947866074820304898'))
const chapterId = ref(String(route.query.chapterId || ''))
const starting = ref(false)

async function start() {
  if (!courseId.value) {
    ElMessage.warning('请输入课程 ID')
    return
  }
  starting.value = true
  try {
    const res = await startChapterExam(courseId.value, chapterId.value || undefined)
    sessionStorage.setItem(`practice_active_${res.data.practiceId}`, JSON.stringify(res.data))
    router.push({ name: 'ExamSession', params: { practiceId: res.data.practiceId } })
  } catch (err) {
    ElMessage.error(err.message || '发起考试失败')
  } finally {
    starting.value = false
  }
}
</script>

<style scoped>
.exam-page {
  background: var(--claude-bg); max-width: 820px; min-height: calc(100vh - 61px);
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
.actions { display: flex; gap: 10px; margin-top: 18px; }
.actions .el-button { margin: 0; }
.panel { padding: 24px; background: var(--claude-card); border: 1px solid var(--claude-border); border-radius: 8px; }
.field-row { display: flex; align-items: center; gap: 12px; margin-bottom: 14px; }
.field-label { width: 80px; font-size: 14px; white-space: nowrap; }
.hint { margin: 4px 0 12px; color: var(--claude-muted); font-size: 12px; }
.exam-rules { margin: 0; padding-left: 20px; color: var(--claude-muted); font-size: 13px; line-height: 1.9; }
@media (max-width: 640px) {
  .exam-page { padding: 24px 16px 48px; }
  .yj-heading { align-items: flex-start; flex-direction: column; padding: 22px 20px; }
  .field-row { flex-wrap: wrap; }
}
</style>
