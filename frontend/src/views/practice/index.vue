<template>
  <div>
    <site-header />
    <main class="practice-page">
      <header class="yj-heading">
        <div class="heading-left">
          <button type="button" class="breadcrumb" @click="router.push('/ucenter')">
            <span aria-hidden="true">‹</span> 返回个人中心
          </button>
          <h1>自主练习</h1>
        </div>
        <button type="button" class="history-link" @click="router.push('/practice/history')">
          <el-icon><Document /></el-icon>
          <span>练习记录</span>
        </button>
      </header>

      <div class="layout">
        <!-- 左栏：选择课程 -->
        <aside v-loading="loadingCourses" class="panel course-panel">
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
                <strong class="option-title" :title="course.title">{{ course.title }}</strong>
                <span class="option-meta">{{ course.lessonNum || 0 }} 课时</span>
              </div>
            </button>
          </div>
          <div v-else-if="!loadingCourses" class="empty">
            <p>暂无已开通课程</p>
          </div>
        </aside>

        <!-- 右栏：选择知识点 + 固定底部操作栏 -->
        <section v-loading="loadingVideos" class="panel knowledge-panel">
          <div class="list-head">
            <div class="step-head-group">
              <div class="step-head">
                <span class="step-badge">2</span>
                <h2>选择知识点</h2>
              </div>
              <el-button
                v-if="videos.length"
                link
                type="primary"
                class="select-all-btn"
                @click="toggleSelectAll"
              >
                {{ allSelected ? '取消全选' : '全选' }}
              </el-button>
            </div>
            <div v-if="videos.length" class="progress-block">
              <div class="progress-meta">
                <span>已选择视频</span>
                <strong>{{ selected.length }}/{{ videos.length }}</strong>
              </div>
              <div class="progress-track">
                <div class="progress-fill" :style="{ width: selectionPercent + '%' }" />
              </div>
            </div>
          </div>

          <p v-if="videos.length" class="selection-hint">
            <el-icon><InfoFilled /></el-icon>
            知识点须按顺序连续选择，跳选不予选中
          </p>
          <template v-if="videos.length">
            <el-checkbox-group :key="groupKey" :model-value="selected" class="video-list" @change="onSelectionChange">
              <label
                v-for="(video, index) in videos"
                :key="video.videoId"
                class="video-item"
                :class="{
                  'is-checked': selected.includes(video.videoId),
                  'is-locked': isLocked(index),
                  'is-next': isNext(index)
                }"
              >
                <el-checkbox :value="video.videoId">
                  <span class="video-title">{{ video.title }}</span>
                </el-checkbox>
                <span class="video-meta">
                  第 {{ video.sort }} 节 · {{ formatSeconds(video.durationSeconds) }} 分钟
                </span>
                <el-icon v-if="isLocked(index)" class="lock-icon"><Lock /></el-icon>
              </label>
            </el-checkbox-group>
          </template>
          <div v-else-if="!loadingVideos" class="empty">
            <p>{{ courseId ? (loaded ? '该课程暂无已学完的视频' : '正在加载视频…') : '请先选择课程' }}</p>
          </div>

          <div class="action-bar">
            <p v-if="!selected.length" class="action-tip">选择知识点后即可开始练习</p>
            <div class="action-row">
              <div class="summary">
                <span>已选 <strong>{{ selected.length }}</strong> 个视频</span>
                <span>累计 <strong :class="{ 'is-invalid': outOfRange }">{{ selectedMinutes }}</strong> 分钟</span>
                <span class="range">45–120 分钟</span>
              </div>
              <el-button type="primary" :loading="starting" :disabled="!canStart" @click="start">
                {{ selected.length ? '开始练习' : '请先选择知识点' }}
              </el-button>
            </div>
            <el-alert
              v-if="outOfRange && selected.length"
              type="warning"
              :closable="false"
              show-icon
              :title="`时长需控制在 45–120 分钟，当前相差 ${diffMinutes} 分钟`"
            />
          </div>
        </section>
      </div>
    </main>

    <ProgressModal
      v-model="progressVisible"
      scene="practice"
      title="正在生成练习试卷"
      :summary="progressSummary"
    />

    <GenerateErrorModal
      v-model="errorVisible"
      scene="practice"
      :message="errorMessage"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Document, InfoFilled, Lock } from '@element-plus/icons-vue'

import SiteHeader from '@/components/SiteHeader.vue'
import { getUsersCourseList } from '@/api/mbz'
import { getAvailableVideos, startPractice } from '@/api/practice'
import { resolveCourseCover } from '@/constants/subjects'
import ProgressModal from './components/ProgressModal.vue'
import GenerateErrorModal from './components/GenerateErrorModal.vue'
import { GENERATE_BUSY_MESSAGE, hasQuestions, resolveErrorMessage } from './components/generateError'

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
const errorVisible = ref(false)
const errorMessage = ref(GENERATE_BUSY_MESSAGE)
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

// 按序连续选择的视觉状态（后端 FR-010 强制，前端只做可视化，不放开跳选）：
// selected 始终是自 0 起的连续段，下标 index < selected.length 为已选，
// index === selected.length 为「下一节」（高亮可点），再之后为锁定置灰。
const selectionPercent = computed(() =>
  videos.value.length ? Math.round((selected.value.length / videos.value.length) * 100) : 0
)
const allSelected = computed(() => videos.value.length > 0 && selected.value.length === videos.value.length)

// 全选按视频顺序整体选中（天然满足连续选择规则）；再次点击清空选择。
function toggleSelectAll() {
  if (allSelected.value) {
    selected.value = []
  } else {
    selected.value = videos.value.map((v) => v.videoId)
  }
  groupKey.value += 1
}

function isLocked(index) {
  return index > selected.value.length
}
function isNext(index) {
  return index === selected.value.length && !selected.value.includes(videos.value[index]?.videoId)
}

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
    // 模型/后台出题失败时，后端仍可能返回 practiceId 但题目为空；此时不得进入作答页。
    if (!hasQuestions(res.data)) {
      progressVisible.value = false
      errorMessage.value = GENERATE_BUSY_MESSAGE
      errorVisible.value = true
      return
    }
    const active = {
      ...res.data,
      courseTitle: courses.value.find((c) => String(c.id) === courseId.value)?.title || ''
    }
    sessionStorage.setItem(`practice_active_${res.data.practiceId}`, JSON.stringify(active))
    // 先停表关窗再跳转，避免弹窗残留在作答页。
    progressVisible.value = false
    router.push({ name: 'PracticeSession', params: { practiceId: res.data.practiceId } })
  } catch (err) {
    // 网络/后台崩溃或业务错误：关闭进度弹窗，改用可自主关闭的提示，停留在本页供重试。
    progressVisible.value = false
    errorMessage.value = resolveErrorMessage(err.message)
    errorVisible.value = true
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
  width: min(94vw, 1440px);
  min-height: calc(100vh - 61px);
  margin: 0 auto;
  padding: 32px 0 64px;
  color: var(--claude-ink);
}
.yj-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 22px;
}
.heading-left { display: grid; gap: 8px; }
.breadcrumb {
  justify-self: start;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--claude-muted);
  font-size: 13px;
  cursor: pointer;
  transition: color 0.18s ease;
}
.breadcrumb:hover { color: var(--claude-accent); }
.breadcrumb span { font-size: 18px; line-height: 1; }
h1 { margin: 0; font-size: clamp(26px, 3vw, 36px); font-weight: 400; letter-spacing: -.02em; }
.history-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 14px;
  border: 1px solid var(--claude-border);
  border-radius: 999px;
  background: var(--claude-card);
  color: var(--claude-muted);
  font-size: 13px;
  cursor: pointer;
  transition: border-color 0.18s ease, color 0.18s ease;
}
.history-link:hover { border-color: var(--claude-accent); color: var(--claude-accent); }

/* 左右分栏：两栏等高，各自独立滚动，互不影响 */
.layout {
  display: grid;
  grid-template-columns: 258px minmax(0, 1fr);
  align-items: stretch;
  gap: 20px;
  height: calc(100vh - 210px);
  min-height: 520px;
}
.panel {
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
  padding: 20px 22px;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 12px;
}
.step-head { display: flex; align-items: center; flex-shrink: 0; gap: 10px; }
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

/* 左栏课程卡片：一行一个、等比例缩小，列表区独立滚动；四周留白保证选中绿框完整显示 */
.course-picker {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 12px;
  margin-top: 14px;
  padding: 3px 8px 6px 3px;
  flex: 1;
  min-height: 0;
  overflow-y: auto;
}
.course-option {
  display: flex;
  flex-direction: column;
  padding: 0;
  overflow: hidden;
  text-align: left;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 8px;
  cursor: pointer;
  transition: border-color 0.2s ease, transform 0.2s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.2s ease;
}
.course-option:hover {
  transform: translateY(-2px);
  border-color: var(--claude-border-hover);
  box-shadow: 0 6px 18px rgb(17 19 23 / 6%);
}
.course-option.is-selected {
  border-color: var(--claude-accent);
  box-shadow: 0 0 0 1px var(--claude-accent), 0 6px 18px rgb(30 90 99 / 10%);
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
  gap: 5px;
  padding: 12px 14px 14px;
}
.option-title {
  color: var(--claude-ink);
  font-size: 14px;
  font-weight: 500;
  line-height: 1.35;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.option-meta { color: var(--claude-muted); font-size: 12px; }

/* 右栏头部：进度条 5/8 */
.list-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 12px;
  flex-shrink: 0;
}
.step-head-group { display: flex; align-items: center; gap: 8px; }
.select-all-btn.el-button {
  height: 26px;
  padding: 0 6px;
  font-size: 12px;
  font-weight: 500;
}
.progress-block { min-width: 180px; max-width: 320px; flex: 1; }
.progress-meta {
  display: flex;
  align-items: baseline;
  justify-content: flex-end;
  gap: 6px;
  margin-bottom: 6px;
  color: var(--claude-muted);
  font-size: 12px;
}
.progress-meta strong { color: var(--claude-accent); font-size: 14px; font-variant-numeric: tabular-nums; }
.progress-track {
  height: 6px;
  border-radius: 999px;
  background: var(--claude-accent-soft);
  overflow: hidden;
}
.progress-fill {
  height: 100%;
  border-radius: 999px;
  background: var(--claude-accent);
  transition: width 0.25s ease;
}

/* 按序提示：鲜艳绿色 */
.selection-hint {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0 0 14px;
  padding: 8px 12px;
  border-radius: 6px;
  background: #e9f6ee;
  color: #1a7f47;
  font-size: 12px;
  font-weight: 500;
  flex-shrink: 0;
}
/* 知识点列表区：面板内独立滚动；锁图标绝对定位，时长右边界对齐 */
.video-list {
  display: grid;
  align-content: start;
  gap: 9px;
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding-right: 4px;
}
.video-item {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 11px 34px 11px 14px;
  border: 1px solid var(--claude-border);
  border-radius: 8px;
  cursor: pointer;
  transition: border-color 0.18s ease, background-color 0.18s ease, opacity 0.18s ease;
}
.video-item:hover { border-color: var(--claude-border-hover); }
.video-item.is-checked { border-color: var(--claude-accent); background: var(--claude-accent-soft); }
/* 下一节：高亮待选 */
.video-item.is-next {
  border-color: var(--claude-accent);
  box-shadow: 0 0 0 1px var(--claude-accent-soft);
  background: var(--claude-card);
}
/* 锁定：置灰 + 锁图标 */
.video-item.is-locked {
  opacity: 0.5;
  background: var(--claude-surface);
  cursor: not-allowed;
}
.video-item.is-locked:hover { border-color: var(--claude-border); }
.video-title { font-size: 14px; }
.video-meta { color: var(--claude-muted); font-size: 13px; font-variant-numeric: tabular-nums; white-space: nowrap; }
/* 锁图标固定在最右侧槽位，锁定/未锁定时长文本右边界一致 */
.lock-icon {
  position: absolute;
  right: 12px;
  top: 50%;
  transform: translateY(-50%);
  color: var(--claude-muted);
  font-size: 14px;
}
.empty { padding: 32px 20px; text-align: center; color: var(--claude-muted); font-size: 14px; }

/* 底部操作栏：固定在右栏底部，不随知识点列表滚动 */
.action-bar {
  flex-shrink: 0;
  display: grid;
  gap: 8px;
  margin-top: 12px;
  padding: 12px 0 2px;
  border-top: 1px solid var(--claude-border);
  background: var(--claude-card);
}
/* 提示置顶 */
.action-tip { margin: 0 0 2px; color: var(--claude-muted); font-size: 12px; }
/* 累计信息与按钮同一行，按钮靠最右侧，宽度约 1/6 */
.action-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.summary { display: flex; flex-wrap: wrap; align-items: baseline; gap: 18px; font-size: 13px; color: var(--claude-muted); }
.summary strong { color: var(--claude-ink); font-size: 15px; }
.summary strong.is-invalid { color: #d48806; }
.summary .range { font-size: 12px; }
.action-bar .el-button {
  width: calc(100% / 6);
  min-width: 112px;
  min-height: 38px;
  padding: 7px 12px;
  white-space: nowrap;
  flex-shrink: 0;
}

/* 窄屏堆叠：取消固定高度与内部滚动，由页面整体滚动 */
@media (max-width: 900px) {
  .layout { grid-template-columns: minmax(0, 1fr); height: auto; min-height: 0; }
  .panel { overflow: visible; }
  .course-picker {
    grid-template-columns: minmax(0, 1fr);
    flex: none;
    min-height: 0;
    overflow: visible;
  }
  .video-list { flex: none; min-height: 0; overflow: visible; }
  .action-row { flex-wrap: wrap; }
  .action-bar .el-button { width: auto; min-width: 132px; }
}
@media (max-width: 640px) {
  .practice-page { width: calc(100% - 24px); padding: 20px 0 48px; }
  .yj-heading { align-items: flex-start; }
  .panel { padding: 16px 14px; }
  .course-picker { gap: 10px; }
  .list-head { flex-wrap: wrap; }
  .progress-block { max-width: none; width: 100%; }
  .progress-meta { justify-content: flex-start; }
  .video-item { flex-wrap: wrap; padding: 11px 34px 11px 12px; }
  .action-row { flex-wrap: wrap; }
  .action-bar .el-button { width: 100%; min-width: 0; }
  .summary { gap: 10px 16px; }
}
</style>
