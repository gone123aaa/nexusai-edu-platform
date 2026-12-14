<template>
  <div>
    <site-header />
    <main class="practice-page">
      <header class="yj-heading">
        <h1>自主练习</h1>
        <div class="actions">
          <el-button @click="router.push('/practice/history')">练习记录</el-button>
          <el-button @click="router.push('/my-courses')">返回我的课程</el-button>
        </div>
      </header>

      <section v-loading="loadingCourses" class="panel">
        <div class="step-head">
          <span class="step-badge">1</span>
          <h2>选择课程</h2>
        </div>
        <div v-if="courses.length" class="course-picker">
          <button
            v-for="course in courses"
            :key="course.id"
            type="button"
            class="course-option"
            :class="{ 'is-selected': String(course.id) === courseId }"
            @click="selectCourse(course)"
          >
            <div class="option-cover">
              <img :src="resolveCourseCover(course)" alt="">
            </div>
            <div class="option-body">
              <strong class="option-title">{{ course.title }}</strong>
              <span class="option-meta">{{ course.lessonNum || 0 }} 课时</span>
            </div>
          </button>
        </div>
        <div v-else-if="!loadingCourses" class="empty">
          <p>暂无已开通课程</p>
        </div>
      </section>

      <section v-loading="loadingVideos" class="panel">
        <div class="list-head">
          <div class="step-head">
            <span class="step-badge">2</span>
            <h2>选择知识点</h2>
          </div>
          <span v-if="videos.length">已学完视频 {{ videos.length }} 个</span>
        </div>
        <p v-if="videos.length" class="selection-hint">知识点须按顺序连续选择，跳选不予选中</p>
        <template v-if="videos.length">
          <el-checkbox-group :key="groupKey" :model-value="selected" class="video-list" @change="onSelectionChange">
            <label
              v-for="video in videos"
              :key="video.videoId"
              class="video-item"
              :class="{ 'is-checked': selected.includes(video.videoId) }"
            >
              <el-checkbox :value="video.videoId">
                <span class="video-title">{{ video.title }}</span>
              </el-checkbox>
              <span class="video-meta">第 {{ video.sort }} 节 · {{ formatSeconds(video.durationSeconds) }} 分钟</span>
            </label>
          </el-checkbox-group>
        </template>
        <div v-else-if="!loadingVideos" class="empty">
          <p>{{ courseId ? (loaded ? '该课程暂无已学完的视频' : '正在加载视频…') : '请先选择课程' }}</p>
        </div>
      </section>

      <section class="panel summary-panel">
        <div class="summary">
          <span>已选 {{ selected.length }} 个视频</span>
          <span>累计 <strong :class="{ 'is-invalid': outOfRange }">{{ selectedMinutes }}</strong> 分钟</span>
          <span class="range">可选范围 45–120 分钟</span>
        </div>
        <el-alert
          v-if="outOfRange && selected.length"
          type="warning"
          :closable="false"
          show-icon
          :title="`时长需控制在 45–120 分钟，当前相差 ${diffMinutes} 分钟`"
        />
        <div class="actions">
          <el-button type="primary" :loading="starting" :disabled="!canStart" @click="start">
            开始练习
          </el-button>
        </div>
      </section>
    </main>

    <ProgressModal
      v-model="progressVisible"
      scene="practice"
      title="正在生成练习试卷"
      :summary="progressSummary"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import SiteHeader from '@/components/SiteHeader.vue'
import { getUsersCourseList } from '@/api/mbz'
import { getAvailableVideos, startPractice } from '@/api/practice'
import { resolveCourseCover } from '@/constants/subjects'
import ProgressModal from './components/ProgressModal.vue'

const route = useRoute()
const router = useRouter()

const courses = ref([])
const loadingCourses = ref(false)
const courseId = ref(String(route.query.courseId || ''))
const videos = ref([])
const selected = ref([])
const loadingVideos = ref(false)
const loaded = ref(false)
const starting = ref(false)
const progressVisible = ref(false)
const progressSummary = ref('')
const groupKey = ref(0) // 跳选被拒时强制 remount，让 checkbox 回弹到受控值

const selectedSeconds = computed(() =>
  videos.value
    .filter((v) => selected.value.includes(v.videoId))
    .reduce((sum, v) => sum + Number(v.durationSeconds || 0), 0)
)
const selectedMinutes = computed(() => Number((selectedSeconds.value / 60).toFixed(1)))
const outOfRange = computed(() => selectedSeconds.value < 2700 || selectedSeconds.value > 7200)
const diffMinutes = computed(() => {
  if (selectedSeconds.value < 2700) return Number(((2700 - selectedSeconds.value) / 60).toFixed(1))
  return Number(((selectedSeconds.value - 7200) / 60).toFixed(1))
})
const canStart = computed(() => Boolean(courseId.value) && selected.value.length > 0 && !outOfRange.value)

// SRS FR-010：知识点按列表（后端已按 sort 排序）下标连续选择，每次只选一条，不能跳选。
function onSelectionChange(next) {
  const list = Array.isArray(next) ? next : []
  const order = videos.value.map((v) => v.videoId)
  const prev = selected.value
  const was = new Set(prev)
  const is = new Set(list)
  const added = list.filter((id) => !was.has(id))
  const removed = prev.filter((id) => !is.has(id))

  // 新增：只允许紧邻当前连续段的下一条（区间左右端点相邻），跳选拒绝并回弹
  if (added.length) {
    const idx = order.indexOf(added[0])
    const prevIdx = prev.map((id) => order.indexOf(id)).filter((i) => i >= 0)
    const canAdd = idx >= 0 && (
      prevIdx.length === 0 ||
      prevIdx.some((i) => i === idx - 1 || i === idx + 1)
    )
    if (!canAdd) {
      groupKey.value += 1
      ElMessage.warning('知识点必须连续选择，请先选择相邻的知识点')
      return
    }
    selected.value = [...prev, added[0]]
    return
  }

  // 取消：收缩为连续段（从最小下标起连续的部分），避免留下空洞
  if (removed.length) {
    const kept = [
      ...new Set(list.map((id) => order.indexOf(id)).filter((i) => i >= 0)),
    ].sort((a, b) => a - b)
    const contiguous = []
    for (let i = 0; i < kept.length && kept[i] === kept[0] + i; i += 1) {
      contiguous.push(order[kept[i]])
    }
    selected.value = contiguous
    return
  }

  selected.value = list
}

// 每个知识点右侧时长只显示整数（四舍五入）；累计时长仍用精确 durationSeconds 计算。
function formatSeconds(value) {
  return Math.round(Number(value || 0) / 60)
}

async function loadCourses() {
  loadingCourses.value = true
  try {
    const { data } = await getUsersCourseList(1, 50, {})
    courses.value = data.items || data.rows || []
    if (courses.value.length) {
      const matched = courses.value.find((item) => String(item.id) === courseId.value)
      const initial = matched || courses.value[0]
      courseId.value = String(initial.id)
      await loadVideos()
    }
  } catch {
    ElMessage.error('已购课程加载失败')
  } finally {
    loadingCourses.value = false
  }
}

function selectCourse(course) {
  const nextId = String(course.id)
  if (nextId === courseId.value && loaded.value) return
  courseId.value = nextId
  loadVideos()
}

async function loadVideos() {
  if (!courseId.value) return
  loadingVideos.value = true
  selected.value = []
  loaded.value = false
  try {
    const res = await getAvailableVideos(courseId.value)
    videos.value = res.data?.videos || []
    loaded.value = true
  } catch (err) {
    ElMessage.error(err.message || '视频加载失败')
    videos.value = []
  } finally {
    loadingVideos.value = false
  }
}

async function start() {
  if (!canStart.value || starting.value) return
  starting.value = true
  progressSummary.value = `已选 ${selected.value.length} 个知识点 · 累计 ${selectedMinutes.value} 分钟`
  progressVisible.value = true
  try {
    const res = await startPractice(courseId.value, selected.value)
    sessionStorage.setItem(`practice_active_${res.data.practiceId}`, JSON.stringify(res.data))
    // 先停表关窗再跳转，避免弹窗残留在作答页。
    progressVisible.value = false
    router.push({ name: 'PracticeSession', params: { practiceId: res.data.practiceId } })
  } catch (err) {
    // 业务错误保留原页面已选状态，弹窗关闭后用页面级提示反馈准确原因。
    progressVisible.value = false
    ElMessage.error(err.message || '发起练习失败')
  } finally {
    starting.value = false
  }
}

onMounted(() => {
  loadCourses()
})
</script>

<style scoped>
.practice-page {
  background: var(--claude-bg);
  width: min(92vw, 1280px);
  min-height: calc(100vh - 61px);
  margin: 0 auto;
  padding: 48px 0 80px;
  color: var(--claude-ink);
}
.yj-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 28px;
}
h1 { margin: 0; font-size: clamp(28px, 3.2vw, 40px); font-weight: 400; letter-spacing: -.02em; }
.actions { display: flex; flex-wrap: wrap; gap: 10px; }
.actions .el-button { margin: 0; }
.panel {
  margin-bottom: 20px;
  padding: 24px 28px;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 12px;
}
.step-head { display: flex; align-items: center; gap: 10px; }
.step-badge {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--claude-accent);
  color: var(--claude-card);
  font-size: 12px;
  font-weight: 600;
}
.step-head h2 { margin: 0; font-size: 16px; font-weight: 500; }
.course-picker {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 260px));
  gap: 16px;
  margin-top: 18px;
}
.course-option {
  display: flex;
  flex-direction: column;
  padding: 0;
  overflow: hidden;
  text-align: left;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 10px;
  cursor: pointer;
  transition: border-color 0.2s ease, transform 0.2s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.2s ease;
}
.course-option:hover {
  transform: translateY(-2px);
  border-color: var(--claude-border-hover);
  box-shadow: 0 8px 24px rgb(17 19 23 / 6%);
}
.course-option.is-selected {
  border-color: var(--claude-accent);
  box-shadow: 0 0 0 1px var(--claude-accent), 0 8px 24px rgb(30 90 99 / 10%);
}
.option-cover {
  position: relative;
  padding-top: 56.25%;
  background: var(--claude-surface);
  overflow: hidden;
}
.option-cover img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.option-body {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 12px 14px 14px;
}
.option-title {
  color: var(--claude-ink);
  font-size: 14px;
  font-weight: 500;
  line-height: 1.4;
  overflow-wrap: anywhere;
  white-space: normal;
}
.option-meta {
  color: var(--claude-muted);
  font-size: 12px;
}
.list-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 6px; }
.list-head > span { color: var(--claude-muted); font-size: 13px; }
.selection-hint { margin: 0 0 14px; color: var(--claude-accent); font-size: 12px; }
.video-list { display: grid; gap: 10px; }
.video-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  border: 1px solid var(--claude-border);
  border-radius: 8px;
  cursor: pointer;
  transition: border-color 0.18s ease, background-color 0.18s ease;
}
.video-item:hover { border-color: var(--claude-border-hover); }
.video-item.is-checked { border-color: var(--claude-accent); background: var(--claude-accent-soft); }
.video-item :deep(.el-checkbox) { min-width: 0; height: auto; margin-right: 0; }
.video-item :deep(.el-checkbox__label) { white-space: normal; overflow-wrap: anywhere; }
.video-title { font-size: 14px; line-height: 1.6; }
.video-meta { flex: none; color: var(--claude-muted); font-size: 13px; font-variant-numeric: tabular-nums; }
.empty { padding: 32px 20px; text-align: center; color: var(--claude-muted); font-size: 14px; }
.summary-panel { display: grid; gap: 14px; }
.summary { display: flex; flex-wrap: wrap; align-items: baseline; gap: 20px; font-size: 14px; color: var(--claude-muted); }
.summary strong { color: var(--claude-ink); font-size: 16px; }
.summary strong.is-invalid { color: #d48806; }
.summary .range { margin-left: auto; }
@media (max-width: 640px) {
  .practice-page { width: calc(100% - 24px); padding: 20px 0 48px; }
  .yj-heading { align-items: flex-start; flex-direction: column; margin-bottom: 18px; }
  .panel { padding: 16px 14px; margin-bottom: 14px; }
  .course-picker { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .list-head { flex-wrap: wrap; }
  .video-item { flex-wrap: wrap; padding: 12px; }
  .summary { gap: 10px 16px; }
  .summary .range { margin-left: 0; }
  .summary-panel .el-button { width: 100%; min-height: 42px; }
}
</style>
