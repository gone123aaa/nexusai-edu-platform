<template>
  <div>
    <site-header />
    <main class="practice-page">
      <header class="yj-heading">
        <div>
          <p class="eyebrow">个人学习空间 · 自主练习</p>
          <h1>自主练习</h1>
          <p class="subtitle">勾选已学完的视频，系统按内容生成练习题；知识点须按节次连续选择</p>
        </div>
        <div class="actions">
          <el-button @click="router.push('/practice/history')">练习记录</el-button>
          <el-button @click="router.push('/my-courses')">返回我的课程</el-button>
        </div>
      </header>

      <section class="panel">
        <div class="field-row">
          <label class="field-label" for="course-id">课程 ID</label>
          <el-input
            id="course-id"
            v-model="courseId"
            placeholder="输入课程 ID"
            clearable
            @change="loadVideos"
          />
          <el-button type="primary" :loading="loadingVideos" @click="loadVideos">加载视频</el-button>
        </div>
        <p class="hint">已预置示例课程，可直接点击「加载视频」体验；入口按钮由课程页内嵌跳转并带入 courseId。</p>
      </section>

      <section v-loading="loadingVideos" class="panel">
        <template v-if="videos.length">
          <div class="list-head">
            <h2>{{ courseTitle }}</h2>
            <span>已学完视频 {{ videos.length }} 个</span>
          </div>
          <el-checkbox-group :model-value="selected" class="video-list" @change="onSelectionChange">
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
          <p>{{ loaded ? '该课程暂无已学完的视频' : '点击「加载视频」查看可选视频' }}</p>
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
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import SiteHeader from '@/components/SiteHeader.vue'
import { getAvailableVideos, startPractice } from '@/api/practice'

const route = useRoute()
const router = useRouter()

const courseId = ref(String(route.query.courseId || '1947866074820304898'))
const courseTitle = ref('')
const videos = ref([])
const selected = ref([])
const loadingVideos = ref(false)
const loaded = ref(false)
const starting = ref(false)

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
const canStart = computed(() => selected.value.length > 0 && !outOfRange.value)

// SRS FR-010：知识点按列表（后端已按 sort 排序）下标连续选择，不能跳选。
// 新增勾选时补齐 min~max 闭区间（选第 1、3 个会自动带上第 2 个）；
// 取消勾选时收缩为左侧连续段（取消中间项会丢弃其右侧），保证 videoIds 恒连续。
function onSelectionChange(next) {
  if (!Array.isArray(next) || next.length === 0) {
    selected.value = []
    return
  }
  const order = videos.value.map((v) => v.videoId)
  const picked = [
    ...new Set(next.map((id) => order.indexOf(id)).filter((i) => i >= 0)),
  ].sort((a, b) => a - b)
  if (!picked.length) {
    selected.value = []
    return
  }
  const isAdding = next.some((id) => !selected.value.includes(id))
  if (isAdding) {
    const contiguous = []
    for (let i = picked[0]; i <= picked[picked.length - 1]; i += 1) {
      contiguous.push(order[i])
    }
    selected.value = contiguous
    return
  }
  // 取消操作：保留从首个下标起不间断的连续段
  const contiguous = []
  for (let i = 0; i < picked.length && picked[i] === picked[0] + i; i += 1) {
    contiguous.push(order[picked[i]])
  }
  selected.value = contiguous
}

function formatSeconds(value) {
  return Number((Number(value || 0) / 60).toFixed(1))
}

async function loadVideos() {
  if (!courseId.value) {
    ElMessage.warning('请输入课程 ID')
    return
  }
  loadingVideos.value = true
  selected.value = []
  try {
    const res = await getAvailableVideos(courseId.value)
    courseTitle.value = res.data?.courseTitle || '课程视频'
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
  if (!canStart.value) return
  starting.value = true
  try {
    const res = await startPractice(courseId.value, selected.value)
    sessionStorage.setItem(`practice_active_${res.data.practiceId}`, JSON.stringify(res.data))
    router.push({ name: 'PracticeSession', params: { practiceId: res.data.practiceId } })
  } catch (err) {
    ElMessage.error(err.message || '发起练习失败')
  } finally {
    starting.value = false
  }
}

onMounted(() => {
  loadVideos()
})
</script>

<style scoped>
.practice-page {
  background: var(--claude-bg);
  max-width: 1000px;
  min-height: calc(100vh - 61px);
  margin: 0 auto;
  padding: 40px 32px 64px;
  color: var(--claude-ink);
}
.yj-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 20px;
  padding: 28px 30px;
  border: 1px solid var(--claude-border);
  border-radius: 8px;
  background: var(--claude-surface);
}
.eyebrow { margin: 0 0 10px; color: var(--claude-accent); font-size: 13px; font-weight: 600; letter-spacing: .08em; }
h1 { margin: 0; font-size: clamp(28px, 4vw, 38px); }
.subtitle { color: var(--claude-muted); line-height: 1.6; font-size: 14px; }
.actions { display: flex; flex-wrap: wrap; gap: 10px; }
.actions .el-button { margin: 0; }
.panel {
  margin-bottom: 16px;
  padding: 22px 24px;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 8px;
}
.field-row { display: flex; align-items: center; gap: 12px; }
.field-label { font-size: 14px; white-space: nowrap; }
.hint { margin: 10px 0 0; color: var(--claude-muted); font-size: 12px; }
.list-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 14px; }
.list-head h2 { font-size: 18px; margin: 0; }
.list-head span { color: var(--claude-muted); font-size: 13px; }
.video-list { display: grid; gap: 10px; }
.video-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 14px;
  border: 1px solid var(--claude-border);
  border-radius: 6px;
  cursor: pointer;
}
.video-item.is-checked { border-color: var(--claude-accent); background: var(--claude-surface); }
.video-title { font-size: 14px; }
.video-meta { color: var(--claude-muted); font-size: 13px; font-variant-numeric: tabular-nums; }
.empty { padding: 28px; text-align: center; color: var(--claude-muted); }
.summary-panel { display: grid; gap: 14px; }
.summary { display: flex; flex-wrap: wrap; gap: 20px; font-size: 14px; color: var(--claude-muted); }
.summary strong { color: var(--claude-ink); font-size: 16px; }
.summary strong.is-invalid { color: #d48806; }
.summary .range { margin-left: auto; }
@media (max-width: 640px) {
  .practice-page { padding: 24px 16px 48px; }
  .yj-heading { align-items: flex-start; flex-direction: column; padding: 22px 20px; }
  .field-row { flex-wrap: wrap; }
  .summary .range { margin-left: 0; }
}
</style>
