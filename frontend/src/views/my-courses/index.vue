<template>
  <div>
    <site-header />
    <main class="my-courses-page">
      <header class="yj-heading learning-heading">
        <div>
          <p class="eyebrow">个人学习空间</p>
          <h1>我的课程</h1>
          <p class="subtitle">{{ name || '同学' }}，这里汇总了你已开通的全部课程</p>
        </div>
        <div class="actions">
          <el-button :icon="Refresh" :loading="loading" @click="fetchCourses">刷新</el-button>
          <el-button @click="router.push('/courses')">浏览所有课程</el-button>
          <el-button @click="router.push('/analytics')">学情看板</el-button>
          <el-button @click="router.push('/practice/history')">练习记录</el-button>
          <el-button type="primary" @click="router.push('/chat')">AI 助手</el-button>
        </div>
      </header>

      <dl class="metrics" aria-label="课程概览">
        <div class="metric">
          <dt>已开通课程</dt>
          <dd><strong>{{ total }}</strong> 门</dd>
        </div>
        <div class="metric">
          <dt>本页总课时</dt>
          <dd><strong>{{ totalLessons }}</strong> 课时</dd>
        </div>
        <div class="metric">
          <dt>本页总时长</dt>
          <dd><strong>{{ totalMinutes }}</strong> 分钟</dd>
        </div>
      </dl>

      <section v-loading="loading" class="course-list" aria-label="已开通课程列表" :aria-busy="loading">
        <div v-if="errorMessage" class="result-state">
          <p role="alert">{{ errorMessage }}</p>
          <el-button @click="fetchCourses">重新加载</el-button>
        </div>
        <template v-else-if="items.length">
          <article v-for="item in items" :key="item.id" class="course-card">
            <div class="cover">
              <el-image v-if="item.cover" class="cover-image" :src="item.cover" fit="cover" alt="">
                <template #error>
                  <div class="cover-fallback" aria-hidden="true">
                    <el-icon><Reading /></el-icon>
                  </div>
                </template>
              </el-image>
              <div v-else class="cover-fallback" aria-hidden="true">
                <el-icon><Reading /></el-icon>
              </div>
            </div>
            <div class="course-body">
              <div class="pills">
                <span v-if="item.parentTitle" class="yj-pill yj-pill--accent">{{ item.parentTitle }}</span>
                <span v-if="item.childTitle" class="yj-pill yj-pill--accent">{{ item.childTitle }}</span>
                <span class="yj-pill yj-pill--teal">已开通</span>
              </div>
              <h2>{{ item.title }}</h2>
              <p class="excerpt">{{ stripHtml(item.description) || '系统化课程内容，点击查看简介了解更多。' }}</p>
              <ul class="course-meta">
                <li>{{ item.lessonNum || 0 }} 课时</li>
                <li>约 {{ formatDurationMinutes(item.duration) }} 分钟</li>
                <li>更新于 {{ formatDate(item.gmtModified) }}</li>
              </ul>
              <div class="actions course-actions">
                <el-button type="primary" @click="showUnavailable">开始学习</el-button>
                <el-button @click="router.push({ path: '/practice', query: { courseId: String(item.id) } })">自主练习</el-button>
                <el-button @click="router.push({ path: '/exam', query: { courseId: String(item.id) } })">章节考试</el-button>
                <el-button @click="openDetails(item)">课程简介</el-button>
                <el-button link class="text-btn" @click="showUnavailable">学习资料</el-button>
              </div>
            </div>
          </article>
        </template>
        <div v-else-if="!loading" class="result-state">
          <el-icon class="state-icon" aria-hidden="true"><Reading /></el-icon>
          <p>你还没有已开通的课程</p>
          <el-button @click="router.push('/courses')">去所有课程看看</el-button>
        </div>
      </section>

      <div v-if="total > 0" class="yj-pagination">
        <el-pagination
          background
          layout="total, prev, pager, next"
          :current-page="page"
          :page-size="limit"
          :total="total"
          :pager-count="5"
          @current-change="handlePageChange"
        />
      </div>

      <course-detail-drawer
        :visible="drawerVisible"
        :course="selectedCourse"
        :owned="true"
        @close="drawerVisible = false"
      />
    </main>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Reading, Refresh } from '@element-plus/icons-vue'
import SiteHeader from '@/components/SiteHeader.vue'
import CourseDetailDrawer from '@/components/CourseDetailDrawer.vue'
import { useUserStore } from '@/stores/user'
import { getUsersCourseList } from '@/api/mbz'
import { findSubjectMeta, formatDurationMinutes, stripHtml } from '@/constants/subjects'
import { parseTime } from '@/utils'

const router = useRouter()
const userStore = useUserStore()

const page = ref(1)
const limit = 8
const total = ref(0)
const items = ref([])
const loading = ref(false)
const errorMessage = ref('')
const drawerVisible = ref(false)
const selectedCourse = ref(null)

let requestSeq = 0

const name = computed(() => userStore.name)
const totalLessons = computed(() => items.value.reduce((acc, item) => acc + (Number(item.lessonNum) || 0), 0))
const totalMinutes = computed(() => items.value.reduce((acc, item) => acc + formatDurationMinutes(item.duration), 0))

function formatDate(value) {
  const date = typeof value === 'string' && value.match(/^\d{4}-\d{2}-\d{2}/)
  const formatted = date ? date[0] : parseTime(value, '{y}-{m}-{d}')
  return formatted && !formatted.includes('NaN') ? formatted : '-'
}

async function fetchCourses() {
  const request = ++requestSeq
  loading.value = true
  errorMessage.value = ''
  try {
    const { data } = await getUsersCourseList(page.value, limit, {})
    if (request !== requestSeq) return
    items.value = (data.items || data.rows || []).map((item) => {
      const { parentTitle, childTitle } = findSubjectMeta(item.subjectParentId, item.subjectId)
      return {
        ...item,
        parentTitle: parentTitle || item.parentTitle,
        childTitle: childTitle || item.childTitle
      }
    })
    total.value = Number(data.total) || 0
  } catch {
    if (request === requestSeq) {
      errorMessage.value = '我的课程加载失败，请重试。'
    }
  } finally {
    if (request === requestSeq) {
      loading.value = false
    }
  }
}

function handlePageChange(nextPage) {
  if (nextPage === page.value) return
  page.value = nextPage
  fetchCourses()
}

function openDetails(course) {
  selectedCourse.value = course
  drawerVisible.value = true
}

function showUnavailable() {
  ElMessage.info('当前功能暂未接入对应接口，敬请期待')
}

onMounted(() => {
  fetchCourses()
})

onBeforeUnmount(() => {
  requestSeq++
})
</script>

<style scoped>
.my-courses-page {
  background: var(--claude-bg);
  max-width: 1200px;
  min-height: calc(100vh - 61px);
  margin: 0 auto;
  padding: 40px 40px 64px;
  color: var(--claude-ink);
}
.learning-heading {
  align-items: flex-end;
  margin-bottom: 20px;
  padding: 28px 30px;
  border: 1px solid var(--claude-border);
  border-radius: 8px;
  background: var(--claude-surface);
}
.eyebrow { margin: 0 0 10px; color: var(--claude-accent); font-size: 13px; font-weight: 600; letter-spacing: .08em; }
h1 { margin: 0; font-size: clamp(30px, 4vw, 42px); line-height: 1.2; }
.subtitle { color: var(--claude-muted); line-height: 1.6; font-size: 14px; overflow-wrap: anywhere; }
.actions { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
.actions .el-button { margin: 0; }
.metrics { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; margin: 0 0 28px; }
.metric { padding: 18px 22px; background: var(--claude-card); border: 1px solid var(--claude-border); border-radius: 8px; }
.metric dt, .metric dd { color: var(--claude-muted); font-size: 13px; }
.metric dd { margin: 6px 0 0; font-variant-numeric: tabular-nums; }
.metric strong { color: var(--claude-ink); font-size: clamp(24px, 3vw, 32px); font-weight: 600; }
.course-list { display: grid; gap: 18px; min-height: 180px; }
.course-card {
  display: grid;
  grid-template-columns: 300px minmax(0, 1fr);
  align-items: start;
  gap: 28px;
  padding: 24px;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 8px;
}
.cover { position: relative; padding-top: 56.25%; overflow: hidden; border-radius: 8px; background: var(--claude-surface); }
.cover-image, .cover > .cover-fallback { position: absolute; inset: 0; width: 100%; height: 100%; }
.cover-fallback { display: grid; place-items: center; height: 100%; font-size: 32px; color: var(--claude-muted); }
.pills { display: flex; flex-wrap: wrap; gap: 8px; }
.course-body h2 { font-family: var(--claude-serif); margin: 10px 0 6px; font-size: clamp(21px, 3vw, 28px); line-height: 1.35; overflow-wrap: anywhere; }
.excerpt {
  display: -webkit-box;
  overflow: hidden;
  overflow-wrap: anywhere;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  margin: 0;
  color: var(--claude-muted);
  font-size: 14px;
  line-height: 1.7;
}
.course-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  list-style: none;
  margin: 14px 0 0;
  padding: 0;
  font-size: 13px;
  color: var(--claude-muted);
  font-variant-numeric: tabular-nums;
}
.course-meta li + li::before { content: '·'; margin-right: 12px; }
.course-actions { margin-top: 18px; padding-top: 16px; border-top: 1px solid var(--claude-border); }
.course-actions .text-btn { padding-right: 8px; padding-left: 8px; color: var(--claude-accent); }
.course-actions .text-btn:not(.is-disabled):hover,
.course-actions .text-btn:not(.is-disabled):focus { color: var(--claude-accent-hover); }
.result-state { background: var(--claude-card); padding: 36px 20px; text-align: center; border: 1px solid var(--claude-border); border-radius: 8px; color: var(--claude-muted); }
.result-state .state-icon { font-size: 26px; color: var(--claude-muted); }
.yj-pagination { max-width: 100%; overflow-x: auto; }
@media (max-width: 760px) {
  .my-courses-page { padding: 24px 20px 48px; }
  .learning-heading { align-items: flex-start; flex-direction: column; gap: 16px; padding: 22px 20px; }
  .course-card { grid-template-columns: minmax(0, 1fr); gap: 18px; padding: 16px; }
}
@media (max-width: 480px) {
  .metrics { gap: 8px; }
  .metric { padding: 12px 8px; }
  .course-actions > .el-button { padding-right: 10px; padding-left: 10px; }
}
</style>
