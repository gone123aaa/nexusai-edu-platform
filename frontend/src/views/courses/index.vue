<template>
  <div>
    <site-header />
    <main class="courses-page">
      <header class="yj-heading">
        <h1>所有课程</h1>
        <div class="heading-actions">
          <span class="course-count">共 {{ total }} 门课程</span>
        </div>
      </header>

      <section class="filters" aria-label="筛选课程">
        <div class="filter-row" role="group" aria-labelledby="parent-filter">
          <span id="parent-filter" class="filter-label">课程方向</span>
          <div class="filter-options">
            <button type="button" :aria-pressed="!selectedParentId" @click="selectSubject('', '')">全部</button>
            <button
              v-for="subject in subjects"
              :key="subject.id"
              type="button"
              :aria-pressed="subject.id === selectedParentId"
              @click="selectSubject(subject.id, '')"
            >
              {{ subject.title }}
            </button>
          </div>
        </div>
        <div v-if="activeParent" class="filter-row" role="group" aria-labelledby="child-filter">
          <span id="child-filter" class="filter-label">细分专题</span>
          <div class="filter-options">
            <button
              type="button"
              :aria-pressed="!selectedChildId"
              @click="selectSubject(selectedParentId, '')"
            >
              全部专题
            </button>
            <button
              v-for="subject in activeParent.children"
              :key="subject.id"
              type="button"
              :aria-pressed="subject.id === selectedChildId"
              @click="selectSubject(selectedParentId, subject.id)"
            >
              {{ subject.title }}
            </button>
          </div>
        </div>
      </section>

      <section v-loading="loading && items.length > 0" class="results" aria-label="课程列表" :aria-busy="loading">
        <div v-if="loading && !items.length" class="course-grid" role="status" aria-label="正在加载课程">
          <div v-for="n in 3" :key="n" class="course-card skeleton" aria-hidden="true">
            <div class="cover" />
            <el-skeleton class="course-body" :rows="2" animated />
          </div>
        </div>
        <div v-else-if="errorMessage" class="result-state">
          <p role="alert">{{ errorMessage }}</p>
          <el-button @click="fetchCourses">重新加载</el-button>
        </div>
        <div v-else-if="items.length" class="course-grid">
          <article v-for="item in items" :key="item.id" class="course-card" @click="openDetails(item)">
            <div class="cover">
              <el-image class="cover-image" :src="resolveCourseCover(item)" fit="cover" alt="">
                <template #error>
                  <div class="cover-fallback" aria-hidden="true">
                    <el-icon><Reading /></el-icon>
                  </div>
                </template>
              </el-image>
              <span class="yj-pill yj-pill--muted cover-badge">{{ item.parentTitle || '精品课程' }}</span>
            </div>
            <div class="course-body">
              <p v-if="item.childTitle" class="course-subject">{{ item.childTitle }}</p>
              <h2>{{ item.title }}</h2>
              <p class="excerpt">{{ stripHtml(item.description) || '暂无课程简介' }}</p>
            </div>
            <footer class="course-footer">
              <span>{{ item.lessonNum || 0 }} 课时 · {{ formatDurationMinutes(item.duration) }} 分钟</span>
              <el-button size="small" :aria-label="'查看详情：' + item.title" @click.stop="openDetails(item)">了解课程</el-button>
            </footer>
          </article>
        </div>
        <div v-else-if="!loading" class="result-state">
          <el-icon class="state-icon" aria-hidden="true"><Reading /></el-icon>
          <p>暂无符合条件的课程</p>
          <el-button @click="selectSubject('', '')">查看全部课程</el-button>
        </div>
      </section>

      <div v-if="total > 0 && !errorMessage" class="yj-pagination">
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
        :owned="false"
        @close="drawerVisible = false"
      />
    </main>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Reading } from '@element-plus/icons-vue'
import SiteHeader from '@/components/SiteHeader.vue'
import CourseDetailDrawer from '@/components/CourseDetailDrawer.vue'
import { getFrontCourseList } from '@/api/mbz'
import {
  subjectTree,
  loadSubjectTree,
  findSubjectMeta,
  formatDurationMinutes,
  resolveCourseCover,
  stripHtml
} from '@/constants/subjects'

const route = useRoute()
const router = useRouter()
const subjects = subjectTree

const selectedParentId = ref('')
const selectedChildId = ref('')
const page = ref(1)
const limit = 12
const total = ref(0)
const items = ref([])
const loading = ref(false)
const errorMessage = ref('')
const drawerVisible = ref(false)
const selectedCourse = ref(null)

let requestSeq = 0

const activeParent = computed(() => subjects.value.find((subject) => subject.id === selectedParentId.value))

async function fetchCourses() {
  const request = ++requestSeq
  const query = selectedParentId.value
    ? { subjectId: selectedChildId.value, subjectParentId: selectedParentId.value }
    : {}
  loading.value = true
  errorMessage.value = ''
  try {
    const { data } = await getFrontCourseList(page.value, limit, query)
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
      errorMessage.value = '课程加载失败，请重试。'
    }
  } finally {
    if (request === requestSeq) {
      loading.value = false
    }
  }
}

async function applyRouteFilters(query) {
  // 分类树异步加载：带筛选参数直接进页面时，先等树就绪再解析，避免筛选条件丢失。
  if (!subjects.value.length) await loadSubjectTree()
  const parent = subjects.value.find((subject) => subject.id === query.subjectParentId)
  const child = parent && parent.children.find((subject) => subject.id === query.subjectId)
  selectedParentId.value = parent ? parent.id : ''
  selectedChildId.value = child ? child.id : ''
  page.value = 1
  items.value = []
  total.value = 0
  fetchCourses()
}

function selectSubject(parentId, childId) {
  const currentQuery = route.query
  const query = { ...currentQuery }
  if (parentId) query.subjectParentId = parentId
  else delete query.subjectParentId
  if (childId) query.subjectId = childId
  else delete query.subjectId

  if (query.subjectParentId === currentQuery.subjectParentId && query.subjectId === currentQuery.subjectId) {
    applyRouteFilters(query)
    return
  }
  router.replace({ query })
}

function handlePageChange(nextPage) {
  if (nextPage === page.value) return
  page.value = nextPage
  if (typeof window !== 'undefined' && window.scrollTo) {
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }
  fetchCourses()
}

function openDetails(course) {
  selectedCourse.value = course
  drawerVisible.value = true
}

watch(
  () => route.query,
  (query) => {
    applyRouteFilters(query)
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  requestSeq++
})
</script>

<style scoped>
.courses-page {
  background: var(--claude-bg);
  width: min(92vw, 1480px);
  min-height: calc(100vh - 61px);
  margin: 0 auto;
  padding: clamp(28px, 5.6vh, 52px) 0 calc(100px + env(safe-area-inset-bottom));
  color: var(--claude-ink);
}
.yj-heading { align-items: flex-end; margin-bottom: 32px; }
.eyebrow { margin: 0 0 10px; color: var(--claude-muted); font-size: 12px; font-weight: 500; letter-spacing: .12em; }
h1 { margin: 0; font-size: clamp(32px, 3.4vw, 44px); font-weight: 400; line-height: 1.2; letter-spacing: -.02em; }
.subtitle { color: var(--claude-muted); line-height: 1.6; font-size: 14px; margin-top: 10px; }
.heading-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; }
.course-count { color: var(--claude-muted); font-size: 13px; font-variant-numeric: tabular-nums; }
.filters { border-bottom: 1px solid var(--claude-border); padding-bottom: 8px; }
.filter-row { display: flex; align-items: center; gap: 20px; padding: 10px 0; }
.filter-row + .filter-row { border-top: 1px solid var(--claude-border); padding-top: 14px; }
.filter-label { flex: none; color: var(--claude-muted-light); font-size: 12px; letter-spacing: .04em; }
.filter-options { display: flex; flex-wrap: wrap; gap: 8px 22px; }
.filter-options button {
  position: relative;
  padding: 8px 2px;
  border: none;
  border-bottom: 2px solid transparent;
  border-radius: 0;
  background: transparent;
  color: var(--claude-muted);
  font-size: 14px;
  cursor: pointer;
  transition: color 0.2s ease, border-color 0.2s ease;
}
.filter-options button:hover { color: var(--claude-ink); }
.filter-options button[aria-pressed='true'] {
  color: var(--claude-ink);
  font-weight: 500;
  border-bottom-color: var(--claude-ink);
}
.results { min-height: 220px; margin-top: 36px; }
.course-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 32px; }
.skeleton { pointer-events: none; }
.course-card {
  overflow: hidden;
  background: var(--claude-card);
  display: flex;
  flex-direction: column;
  border: 1px solid var(--claude-border);
  border-radius: 12px;
  box-shadow: var(--surface-shadow);
  cursor: pointer;
  transition: transform 0.28s cubic-bezier(0.22, 1, 0.36, 1), border-color 0.28s ease, box-shadow 0.28s cubic-bezier(0.22, 1, 0.36, 1);
}
.course-card:hover, .course-card:focus-within {
  transform: translateY(-3px);
  border-color: var(--claude-border-hover);
  box-shadow: 0 14px 36px rgb(17 19 23 / 6%);
}
.cover { position: relative; padding-top: 56.25%; overflow: hidden; background: var(--claude-surface); }
.cover-image, .cover > .cover-fallback { position: absolute; inset: 0; width: 100%; height: 100%; transition: transform 0.55s cubic-bezier(0.22, 1, 0.36, 1); }
.course-card:hover .cover-image { transform: scale(1.03); }
.cover-fallback { display: grid; place-items: center; height: 100%; font-size: 32px; color: var(--claude-muted); }
.cover-badge { overflow: hidden; text-overflow: ellipsis; max-width: calc(100% - 28px); background: rgba(255, 255, 255, .90); backdrop-filter: blur(8px); position: absolute; top: 14px; left: 14px; }
.course-body { flex: 1; padding: 22px 22px 16px; min-width: 0; }
.course-subject { margin: 0 0 8px; color: var(--claude-accent); font-size: 12px; font-weight: 500; letter-spacing: .04em; }
.course-body h2, .excerpt {
  display: -webkit-box;
  overflow: hidden;
  overflow-wrap: anywhere;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.course-body h2 { margin: 0; font-size: 18px; font-weight: 500; line-height: 1.45; }
.excerpt { margin: 8px 0 0; color: var(--claude-muted); font-size: 13px; line-height: 1.7; }
.course-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 12px;
  padding: 14px 22px 18px;
  border-top: 1px solid var(--claude-border);
  font-size: 12px;
  color: var(--claude-muted);
  font-variant-numeric: tabular-nums;
}
.result-state { background: var(--claude-surface); padding: 48px 20px; text-align: center; border-radius: 10px; color: var(--claude-muted); }
.result-state .state-icon { font-size: 26px; color: var(--claude-muted); }
.yj-pagination { max-width: 100%; overflow-x: auto; margin-top: 36px; }
@media (min-width: 641px) {
  .course-body h2 { min-height: 2.9em; }
}
@media (max-width: 1120px) {
  .course-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 24px; }
}
@media (max-width: 640px) {
  .courses-page { width: calc(100% - 32px); padding: 32px 0 calc(88px + env(safe-area-inset-bottom)); }
  .yj-heading { align-items: flex-start; flex-direction: column; gap: 12px; }
  .course-grid { grid-template-columns: minmax(0, 1fr); }
  .filter-row { flex-direction: column; align-items: flex-start; gap: 8px; }
}
</style>
