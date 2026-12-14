<template>
  <div>
    <site-header />
    <main class="my-courses-page">
      <header class="yj-heading learning-heading">
        <h1>我的课程</h1>
      </header>

      <div class="metrics-bar">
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
        <el-button class="accent-btn assistant-btn" @click="router.push('/chat')">智能助教</el-button>
      </div>

      <section v-loading="loading && items.length > 0" class="course-list" aria-label="已开通课程列表" :aria-busy="loading">
        <div v-if="loading && !items.length" role="status" aria-label="正在加载课程">
          <div v-for="n in 3" :key="n" class="course-card skeleton" aria-hidden="true">
            <div class="cover" />
            <el-skeleton :rows="2" animated />
          </div>
        </div>
        <div v-else-if="errorMessage" class="result-state">
          <p role="alert">{{ errorMessage }}</p>
          <el-button @click="fetchCourses">重新加载</el-button>
        </div>
        <template v-else-if="items.length">
          <article v-for="item in items" :key="item.id" class="course-card">
            <div class="cover">
              <el-image class="cover-image" :src="resolveCourseCover(item)" fit="cover" alt="">
                <template #error>
                  <div class="cover-fallback" aria-hidden="true">
                    <el-icon><Reading /></el-icon>
                  </div>
                </template>
              </el-image>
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
                <el-button type="primary" @click="openCoursePlayer(item)">开始学习</el-button>
                <el-button @click="openDetails(item)">课程简介</el-button>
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
import { Reading } from '@element-plus/icons-vue'
import SiteHeader from '@/components/SiteHeader.vue'
import CourseDetailDrawer from '@/components/CourseDetailDrawer.vue'
import { getUsersCourseList } from '@/api/mbz'
import {
  findSubjectMeta,
  formatDurationMinutes,
  resolveCourseCover,
  stripHtml
} from '@/constants/subjects'
import { parseTime } from '@/utils'

const router = useRouter()

const page = ref(1)
const limit = 8
const total = ref(0)
const items = ref([])
const loading = ref(false)
const errorMessage = ref('')
const drawerVisible = ref(false)
const selectedCourse = ref(null)

let requestSeq = 0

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

function openCoursePlayer(course) {
  router.push({
    path: `/learn/${encodeURIComponent(String(course.id))}`,
    query: { title: course.title || '课程学习' }
  })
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
  width: min(92vw, 1480px);
  min-height: calc(100vh - 61px);
  margin: 0 auto;
  padding: clamp(28px, 5.6vh, 52px) 0 84px;
  color: var(--claude-ink);
}
.learning-heading {
  align-items: flex-end;
  margin-bottom: 24px;
  padding: 0;
  border: none;
  background: transparent;
}
.eyebrow { margin: 0 0 10px; color: var(--claude-muted); font-size: 12px; font-weight: 500; letter-spacing: .12em; }
h1 { margin: 0; font-size: clamp(32px, 3.4vw, 44px); font-weight: 400; line-height: 1.2; letter-spacing: -.02em; }
.subtitle { color: var(--claude-muted); line-height: 1.6; font-size: 14px; margin-top: 10px; overflow-wrap: anywhere; }
.actions { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
.actions .el-button { margin: 0; }
.metrics-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px 36px;
  margin: 0 0 12px;
  padding: 18px 0 24px;
  border-bottom: 1px solid var(--claude-border);
}
.metrics {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px 36px;
  margin: 0;
  padding: 0;
}
.metric {
  display: flex;
  align-items: baseline;
  gap: 8px;
  padding: 0;
  background: transparent;
  border: none;
  line-height: 1.2;
}
.metric dt { color: var(--claude-muted); font-size: 13px; }
.metric dd { margin: 0; color: var(--claude-muted); font-size: 13px; font-variant-numeric: tabular-nums; }
.metric strong { color: var(--claude-ink); font-size: 20px; font-weight: 500; }
.assistant-btn { margin: 0; }
.course-list { display: flex; flex-direction: column; min-height: 220px; }
.skeleton { pointer-events: none; }
.course-card {
  display: grid;
  grid-template-columns: clamp(280px, 30vw, 380px) minmax(0, 1fr);
  align-items: center;
  gap: clamp(24px, 3vw, 44px);
  padding: clamp(24px, 4vh, 36px) 0;
  background: transparent;
  border: none;
  border-bottom: 1px solid var(--claude-border);
  border-radius: 0;
  transition: background-color 0.25s ease;
}
.cover {
  box-shadow: var(--surface-shadow);
  position: relative;
  padding-top: 56.25%;
  overflow: hidden;
  border-radius: 10px;
  background: var(--claude-surface);
}
.cover-image, .cover > .cover-fallback {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  transition: transform 0.55s cubic-bezier(0.22, 1, 0.36, 1);
}
.course-card:hover .cover-image { transform: scale(1.03); }
.cover-fallback { display: grid; place-items: center; height: 100%; font-size: 32px; color: var(--claude-muted); }
.pills { display: flex; flex-wrap: wrap; gap: 8px; }
.course-body h2 {
  font-family: var(--claude-sans);
  font-weight: 500;
  margin: 14px 0 10px;
  font-size: clamp(22px, 2.2vw, 28px);
  line-height: 1.35;
  letter-spacing: -.01em;
  overflow-wrap: anywhere;
}
.excerpt {
  display: -webkit-box;
  overflow: hidden;
  overflow-wrap: anywhere;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  margin: 0;
  color: var(--claude-muted);
  font-size: 14px;
  line-height: 1.75;
  max-width: 68ch;
}
.course-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  list-style: none;
  margin: 16px 0 0;
  padding: 0;
  font-size: 13px;
  color: var(--claude-muted-light);
  font-variant-numeric: tabular-nums;
}
.course-meta li + li::before { content: '·'; margin-right: 14px; }
.course-actions { margin-top: 24px; padding-top: 0; border-top: none; }
.accent-btn {
  background: linear-gradient(135deg, #2563eb 0%, #4f46e5 100%);
  border-color: transparent;
  color: #ffffff;
  box-shadow: 0 4px 14px rgb(37 99 235 / 24%);
}
.accent-btn:not(.is-disabled):hover,
.accent-btn:not(.is-disabled):focus,
.accent-btn:not(.is-disabled):active {
  background: linear-gradient(135deg, #1d4ed8 0%, #4338ca 100%);
  border-color: transparent;
  color: #ffffff;
  box-shadow: 0 6px 18px rgb(37 99 235 / 34%);
}
.result-state { background: var(--claude-surface); padding: 48px 20px; text-align: center; border-radius: 10px; color: var(--claude-muted); margin-top: 24px; }
.result-state .state-icon { font-size: 26px; color: var(--claude-muted); }
.yj-pagination { max-width: 100%; overflow-x: auto; margin-top: 32px; }
@media (max-width: 960px) {
  .course-card { grid-template-columns: 280px minmax(0, 1fr); gap: 28px; }
}
@media (max-width: 760px) {
  .my-courses-page { width: calc(100% - 28px); padding: 24px 0 48px; }
  .learning-heading { align-items: flex-start; flex-direction: column; gap: 12px; }
  .course-card { grid-template-columns: minmax(0, 1fr); gap: 16px; padding: 24px 0; }
  .course-actions {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
    margin-top: 18px;
  }
  .course-actions > .el-button {
    margin: 0;
    width: 100%;
    min-height: 40px;
  }
}
@media (max-width: 480px) {
  .metrics-bar, .metrics { gap: 10px 16px; }
}
</style>
