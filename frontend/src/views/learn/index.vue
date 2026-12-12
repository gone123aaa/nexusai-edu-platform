<template>
  <div class="learn-shell">
    <site-header />
    <main class="learn-page">
      <header class="learn-topbar">
        <div class="topbar-left">
          <el-button link class="back-btn" @click="router.push('/my-courses')">
            <el-icon><ArrowLeft /></el-icon>
            <span>返回我的课程</span>
          </el-button>
          <h1 class="course-title">{{ courseTitle }}</h1>
        </div>
        <div class="topbar-actions">
          <el-button class="accent-btn" size="small" @click="router.push('/chat')">智能助教</el-button>
          <el-button
            size="small"
            @click="router.push({ path: '/practice', query: { courseId } })"
          >
            自主练习
          </el-button>
          <el-button
            size="small"
            @click="router.push({ path: '/exam', query: { courseId } })"
          >
            章节考试
          </el-button>
        </div>
      </header>

      <div v-if="errorMessage" class="state-box">
        <p role="alert">{{ errorMessage }}</p>
        <el-button type="primary" @click="loadVideos">重新加载</el-button>
      </div>

      <section v-else v-loading="loading" class="learn-grid">
        <div class="player-column">
          <div ref="stageRef" class="video-stage" :class="{ 'is-fullscreen': isFullscreen }">
            <video
              v-if="activeVideoUrl"
              ref="videoRef"
              :key="activeVideoUrl"
              class="video-player"
              :src="activeVideoUrl"
              controls
              playsinline
              webkit-playsinline="true"
              preload="metadata"
              referrerpolicy="no-referrer"
              @loadedmetadata="handleLoadedMetadata"
              @timeupdate="handleTimeUpdate"
              @play="handleVideoPlay"
              @pause="handleVideoPause"
              @seeked="handleVideoSeeked"
              @ended="handleVideoEnded"
              @error="handleVideoError"
            />
            <div v-else class="video-placeholder">
              <el-icon class="placeholder-icon"><VideoPlay /></el-icon>
              <p>{{ videoStatusText }}</p>
            </div>

            <danmaku-overlay
              v-if="activeVideoUrl"
              ref="danmakuRef"
              :items="danmakuList"
              :enabled="danmakuEnabled"
              :paused="isVideoPaused"
              :playback-rate="playbackRate"
            />

            <transition name="resume-fade">
              <div v-if="resumeBanner" class="resume-toast">
                <span>已为你定位至上次观看位置 {{ formatVideoDuration(resumeBanner.seconds) }}</span>
                <button type="button" class="resume-reset-btn" @click="restartFromBeginning">
                  从头播放
                </button>
              </div>
            </transition>
          </div>

          <div v-if="activeVideo" class="danmaku-bar">
            <div class="danmaku-bar-left">
              <el-switch
                v-model="danmakuEnabled"
                inline-prompt
                active-text="弹"
                inactive-text="关"
                aria-label="弹幕开关"
              />
              <span class="danmaku-count">{{ danmakuList.length }} 条弹幕</span>
            </div>

            <div class="danmaku-composer">
              <el-popover placement="top" :width="268" trigger="click">
                <template #reference>
                  <el-button size="small" class="dm-style-btn" title="弹幕颜色与位置设置">
                    <span class="color-dot" :style="{ backgroundColor: danmakuColor }" />
                    <span>样式</span>
                  </el-button>
                </template>
                <div class="dm-settings">
                  <div class="dm-setting-group">
                    <div class="dm-setting-label">弹幕位置</div>
                    <el-radio-group v-model="danmakuMode" size="small">
                      <el-radio-button value="scroll">滚动</el-radio-button>
                      <el-radio-button value="top">顶部</el-radio-button>
                      <el-radio-button value="bottom">底部</el-radio-button>
                    </el-radio-group>
                  </div>
                  <div class="dm-setting-group">
                    <div class="dm-setting-label">
                      <span>弹幕颜色</span>
                      <label class="custom-color-label">
                        自定义
                        <input v-model="danmakuColor" type="color" class="custom-color-input">
                      </label>
                    </div>
                    <div class="color-palette">
                      <button
                        v-for="swatch in DANMAKU_COLORS"
                        :key="swatch"
                        type="button"
                        class="color-swatch"
                        :class="{ 'is-selected': danmakuColor.toUpperCase() === swatch }"
                        :style="{ backgroundColor: swatch }"
                        :aria-label="`选择颜色 ${swatch}`"
                        @click="danmakuColor = swatch"
                      />
                    </div>
                  </div>
                </div>
              </el-popover>

              <el-input
                v-model="danmakuInput"
                size="small"
                maxlength="100"
                clearable
                placeholder="发一条友善的弹幕见证当下…"
                class="dm-input"
                @keyup.enter="handleSendDanmaku"
              />
              <el-button
                type="primary"
                size="small"
                :loading="sendingDanmaku"
                :disabled="!danmakuInput.trim()"
                @click="handleSendDanmaku"
              >
                发送
              </el-button>
            </div>
          </div>

          <div v-if="activeVideo" class="player-controls-bar">
            <div class="nav-controls">
              <el-button size="small" :disabled="!hasPrev" @click="playRelative(-1)">上一节</el-button>
              <el-button size="small" :disabled="!hasNext" @click="playRelative(1)">下一节</el-button>
              <el-checkbox v-model="autoAdvance" size="small">播完自动连播</el-checkbox>
            </div>
            <div class="speed-controls">
              <span class="speed-label">倍速</span>
              <el-radio-group v-model="playbackRate" size="small" @change="applyPlaybackRate">
                <el-radio-button v-for="rate in [1, 1.25, 1.5, 2]" :key="rate" :value="rate">
                  {{ rate }}x
                </el-radio-button>
              </el-radio-group>
              <el-button size="small" class="fullscreen-btn" @click="toggleFullscreen">
                <el-icon><FullScreen /></el-icon>
                <span>{{ isFullscreen ? '退出全屏' : '全屏' }}</span>
              </el-button>
            </div>
          </div>

          <article v-if="activeVideo" class="lesson-detail">
            <div class="lesson-header">
              <div>
                <h2 class="lesson-title">{{ activeVideo.title }}</h2>
                <div class="lesson-meta">
                  <span>时长 {{ formatVideoDuration(activeVideo.duration) }}</span>
                  <span v-if="activeVideo.progress !== null && activeVideo.progress !== undefined">
                    学习进度 {{ formatProgress(activeVideo.progress) }}%
                  </span>
                  <span v-if="Number(activeVideo.progress) >= 80" class="done-tag">已学完</span>
                </div>
              </div>
              <a
                v-if="activeVideo.docUrl"
                class="doc-link"
                :href="activeVideo.docUrl"
                target="_blank"
                rel="noopener noreferrer"
              >
                <el-button size="small" plain>
                  下载课件：{{ activeVideo.docTitle || 'PDF 课件' }}
                </el-button>
              </a>
            </div>

            <el-tabs v-if="activeVideo.summary || activeVideo.courseDocument" v-model="activeNoteTab" class="lesson-tabs">
              <el-tab-pane v-if="activeVideo.summary" label="知识点摘要" name="summary">
                <pre class="note-content">{{ activeVideo.summary }}</pre>
              </el-tab-pane>
              <el-tab-pane v-if="activeVideo.courseDocument" label="视频讲解文档" name="document">
                <pre class="note-content">{{ activeVideo.courseDocument }}</pre>
              </el-tab-pane>
            </el-tabs>
          </article>
        </div>

        <aside class="playlist-column" aria-label="课程章节目录">
          <div class="playlist-head">
            <strong>课程目录</strong>
            <span class="playlist-count">共 {{ videos.length }} 节</span>
          </div>

          <div v-if="!loading && !videos.length" class="playlist-empty">
            暂无可播放的视频章节
          </div>

          <div v-else class="playlist-scroll">
            <div v-for="(group, gIdx) in chapterGroups" :key="group.chapterId" class="chapter-group">
              <div v-if="chapterGroups.length > 1" class="chapter-title">
                第 {{ gIdx + 1 }} 章（{{ group.items.length }} 节）
              </div>
              <button
                v-for="video in group.items"
                :key="video.id"
                type="button"
                class="video-row"
                :class="{ 'is-active': activeVideo && activeVideo.id === video.id }"
                @click="selectVideo(video)"
              >
                <span class="row-index">{{ video._index }}</span>
                <span class="row-main">
                  <span class="row-title">{{ video.title }}</span>
                  <span class="row-sub">
                    <span>{{ formatVideoDuration(video.duration) }}</span>
                    <span v-if="Number(video.progress) >= 80" class="row-done">已完成</span>
                    <span v-else-if="Number(video.progress) > 0">
                      {{ formatProgress(video.progress) }}%
                    </span>
                  </span>
                </span>
              </button>
            </div>
          </div>
        </aside>
      </section>
    </main>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft, FullScreen, VideoPlay } from '@element-plus/icons-vue'
import SiteHeader from '@/components/SiteHeader.vue'
import DanmakuOverlay from './components/DanmakuOverlay.vue'
import { getFrontVideoList, getPlayAuth, getUsersCourseList } from '@/api/mbz'
import {
  getCourseProgress,
  getVideoDanmaku,
  saveVideoProgress,
  sendVideoDanmaku
} from '@/api/video'

const DANMAKU_COLORS = [
  '#FFFFFF',
  '#FE0302',
  '#FF7204',
  '#FFAA02',
  '#FFD302',
  '#FFFF00',
  '#A0EE00',
  '#00CD00',
  '#019899',
  '#4266BE',
  '#89D5FF',
  '#CC0273'
]
const DANMAKU_PREF_KEY = 'mbz_danmaku_enabled'
const PROGRESS_SAVE_INTERVAL_MS = 5000

const route = useRoute()
const router = useRouter()

const courseId = computed(() => String(route.params.courseId || ''))
const resolvedCourseTitle = ref('')
const courseTitle = computed(
  () => resolvedCourseTitle.value || String(route.query.title || '课程学习')
)

const loading = ref(false)
const errorMessage = ref('')
const videos = ref([])
const activeVideo = ref(null)
const activeVideoUrl = ref('')
const videoStatusText = ref('请选择右侧章节视频开始学习')
const playbackRate = ref(1)
const autoAdvance = ref(true)
const activeNoteTab = ref('summary')
const videoRef = ref(null)
const stageRef = ref(null)
const danmakuRef = ref(null)

// Fullscreen state
const isFullscreen = ref(false)

// Resume playback state
const progressMap = ref({})
const lastWatchedVideoId = ref('')
const pendingResumeSeconds = ref(0)
const resumeBanner = ref(null)
let resumeBannerTimer = null
let lastSavedAt = 0

// Danmaku state
const savedDmPref = localStorage.getItem(DANMAKU_PREF_KEY)
const danmakuEnabled = ref(savedDmPref === null ? true : savedDmPref === '1')
const danmakuList = ref([])
const danmakuInput = ref('')
const danmakuColor = ref('#FFFFFF')
const danmakuMode = ref('scroll')
const sendingDanmaku = ref(false)
const isVideoPaused = ref(true)

watch(danmakuEnabled, (val) => {
  try {
    localStorage.setItem(DANMAKU_PREF_KEY, val ? '1' : '0')
  } catch {
    // Ignore storage quota errors
  }
})

const activeIndex = computed(() => {
  if (!activeVideo.value) return -1
  return videos.value.findIndex((item) => item.id === activeVideo.value.id)
})
const hasPrev = computed(() => activeIndex.value > 0)
const hasNext = computed(() => activeIndex.value >= 0 && activeIndex.value < videos.value.length - 1)

const chapterGroups = computed(() => {
  const map = new Map()
  for (const item of videos.value) {
    const key = String(item.chapterId || 'default')
    if (!map.has(key)) {
      map.set(key, { chapterId: key, items: [] })
    }
    map.get(key).items.push(item)
  }
  return Array.from(map.values())
})

function formatVideoDuration(seconds) {
  const total = Math.max(0, Math.round(Number(seconds) || 0))
  const mins = Math.floor(total / 60)
  const secs = total % 60
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
}

function formatProgress(progress) {
  const val = Number(progress)
  if (!Number.isFinite(val)) return 0
  return Math.min(100, Math.max(0, Math.round(val)))
}

function extractDirectUrl(video) {
  const candidates = [
    video?.videoSourceId,
    video?.videoUrl,
    video?.playUrl,
    video?.url
  ]
  for (const candidate of candidates) {
    if (typeof candidate === 'string' && /^https?:\/\//i.test(candidate.trim())) {
      return candidate.trim()
    }
  }
  return ''
}

async function resolvePlayableUrl(video) {
  const direct = extractDirectUrl(video)
  if (direct) return direct

  const sourceId = String(video?.videoSourceId || '').trim()
  if (!sourceId) return ''

  try {
    const res = await getPlayAuth(sourceId)
    const data = res?.data
    if (typeof data === 'string' && /^https?:\/\//i.test(data)) return data
    const nested =
      data?.playUrl ||
      data?.playURL ||
      data?.url ||
      data?.videoUrl ||
      data?.playInfoList?.[0]?.playURL ||
      data?.playInfoList?.[0]?.playUrl
    if (typeof nested === 'string' && /^https?:\/\//i.test(nested)) return nested
  } catch {
    // Fallback handled below
  }
  return ''
}

function localProgressKey(cid) {
  return `mbz_video_progress_${cid}`
}

function readLocalProgress(cid) {
  try {
    const raw = localStorage.getItem(localProgressKey(cid))
    return raw ? JSON.parse(raw) : { lastVideoId: '', items: {} }
  } catch {
    return { lastVideoId: '', items: {} }
  }
}

function writeLocalProgress(cid, videoId, positionSeconds, durationSeconds) {
  try {
    const cache = readLocalProgress(cid)
    cache.lastVideoId = String(videoId)
    cache.items[String(videoId)] = {
      positionSeconds: Number(positionSeconds) || 0,
      durationSeconds: Number(durationSeconds) || 0,
      updatedAt: Date.now()
    }
    localStorage.setItem(localProgressKey(cid), JSON.stringify(cache))
  } catch {
    // Ignore storage quota errors
  }
}

async function loadCourseProgress() {
  const cid = courseId.value
  const local = readLocalProgress(cid)
  const merged = { ...(local.items || {}) }
  let latestId = local.lastVideoId || ''

  try {
    const res = await getCourseProgress(cid)
    const data = res?.data
    if (data?.lastVideoId) {
      latestId = String(data.lastVideoId)
    }
    for (const item of data?.items || []) {
      merged[String(item.videoId)] = {
        positionSeconds: Number(item.positionSeconds) || 0,
        durationSeconds: Number(item.durationSeconds) || 0
      }
    }
  } catch {
    // Fall back to localStorage progress when backend is unreachable
  }

  progressMap.value = merged
  lastWatchedVideoId.value = latestId
}

function persistCurrentProgress(force = false, overridePosition = null) {
  const video = activeVideo.value
  const el = videoRef.value
  if (!video || !courseId.value) return

  const now = Date.now()
  if (!force && now - lastSavedAt < PROGRESS_SAVE_INTERVAL_MS) return

  const rawPos = overridePosition !== null ? overridePosition : Number(el?.currentTime || 0)
  const rawDur = Number(el?.duration || video.duration || 0)
  if (!Number.isFinite(rawPos) || rawPos < 0) return
  if (!force && rawPos < 1) return

  const pos = Number(rawPos.toFixed(2))
  const dur = Number.isFinite(rawDur) && rawDur > 0 ? Number(rawDur.toFixed(2)) : 0

  lastSavedAt = now
  progressMap.value = {
    ...progressMap.value,
    [video.id]: { positionSeconds: pos, durationSeconds: dur }
  }
  lastWatchedVideoId.value = video.id
  writeLocalProgress(courseId.value, video.id, pos, dur)

  saveVideoProgress({
    courseId: courseId.value,
    videoId: video.id,
    positionSeconds: pos,
    durationSeconds: dur
  }).catch(() => {
    // Local cache already saved
  })
}

function clearResumeBanner() {
  if (resumeBannerTimer) {
    clearTimeout(resumeBannerTimer)
    resumeBannerTimer = null
  }
  resumeBanner.value = null
}

function showResumeBanner(seconds) {
  clearResumeBanner()
  resumeBanner.value = { seconds }
  resumeBannerTimer = setTimeout(() => {
    resumeBanner.value = null
    resumeBannerTimer = null
  }, 6000)
}

function restartFromBeginning() {
  if (videoRef.value) {
    videoRef.value.currentTime = 0
    danmakuRef.value?.reset(0)
    videoRef.value.play().catch(() => {})
  }
  persistCurrentProgress(true, 0)
  clearResumeBanner()
}

async function loadVideoDanmaku(videoId) {
  danmakuList.value = []
  try {
    const res = await getVideoDanmaku(videoId)
    danmakuList.value = res?.data?.items || []
  } catch {
    danmakuList.value = []
  }
}

async function handleSendDanmaku() {
  const content = danmakuInput.value.trim()
  if (!content || !activeVideo.value || sendingDanmaku.value) return

  const currentTime = Number(videoRef.value?.currentTime || 0)
  sendingDanmaku.value = true
  try {
    const res = await sendVideoDanmaku({
      courseId: courseId.value,
      videoId: activeVideo.value.id,
      content,
      timeSeconds: Number(currentTime.toFixed(2)),
      color: danmakuColor.value,
      mode: danmakuMode.value
    })
    const created = res?.data
    if (created) {
      danmakuList.value = [...danmakuList.value, created].sort(
        (a, b) => (Number(a.timeSeconds) || 0) - (Number(b.timeSeconds) || 0)
      )
      danmakuRef.value?.pushImmediate(created)
    }
    danmakuInput.value = ''
  } catch (err) {
    ElMessage.error(err?.message || '弹幕发送失败，请稍后重试')
  } finally {
    sendingDanmaku.value = false
  }
}

function handleFullscreenChange() {
  isFullscreen.value = Boolean(document.fullscreenElement)
}

async function toggleFullscreen() {
  const target = stageRef.value || videoRef.value
  if (!target) return
  try {
    if (document.fullscreenElement) {
      await document.exitFullscreen()
    } else if (target.requestFullscreen) {
      await target.requestFullscreen()
    } else if (videoRef.value?.webkitEnterFullscreen) {
      videoRef.value.webkitEnterFullscreen()
    }
  } catch {
    ElMessage.warning('当前浏览器暂不支持该全屏方式')
  }
}

async function selectVideo(video) {
  if (!video) return
  if (activeVideo.value && activeVideo.value.id !== video.id) {
    persistCurrentProgress(true)
  }

  clearResumeBanner()
  activeVideo.value = video
  activeNoteTab.value = video.summary ? 'summary' : 'document'
  videoStatusText.value = '正在加载视频地址...'
  activeVideoUrl.value = ''
  isVideoPaused.value = true

  const saved = progressMap.value[video.id]
  const savedPos = Number(saved?.positionSeconds || 0)
  const savedDur = Number(saved?.durationSeconds || video.duration || 0)
  pendingResumeSeconds.value =
    savedPos >= 3 && (!savedDur || savedDur - savedPos > 5) ? savedPos : 0

  loadVideoDanmaku(video.id)

  const url = await resolvePlayableUrl(video)
  if (url) {
    activeVideoUrl.value = url
    await nextTick()
    applyPlaybackRate()
    danmakuRef.value?.reset(pendingResumeSeconds.value)
  } else {
    videoStatusText.value = '该小节暂未提供可直连播放的视频地址'
  }
}

function handleLoadedMetadata() {
  applyPlaybackRate()
  const el = videoRef.value
  if (!el) return
  const target = pendingResumeSeconds.value
  if (target >= 3 && (!el.duration || el.duration - target > 5)) {
    el.currentTime = target
    danmakuRef.value?.reset(target)
    showResumeBanner(target)
  }
  pendingResumeSeconds.value = 0
}

function handleTimeUpdate() {
  const el = videoRef.value
  if (!el) return
  danmakuRef.value?.syncTime(el.currentTime)
  persistCurrentProgress(false)
}

function handleVideoPlay() {
  isVideoPaused.value = false
}

function handleVideoPause() {
  isVideoPaused.value = true
  persistCurrentProgress(true)
}

function handleVideoSeeked() {
  const el = videoRef.value
  if (!el) return
  danmakuRef.value?.reset(el.currentTime)
  persistCurrentProgress(true)
}

function applyPlaybackRate() {
  if (videoRef.value) {
    videoRef.value.playbackRate = Number(playbackRate.value) || 1
  }
}

function playRelative(delta) {
  const nextIdx = activeIndex.value + delta
  if (nextIdx >= 0 && nextIdx < videos.value.length) {
    selectVideo(videos.value[nextIdx])
  }
}

function handleVideoEnded() {
  isVideoPaused.value = true
  persistCurrentProgress(true, 0)
  if (autoAdvance.value && hasNext.value) {
    playRelative(1)
  }
}

function handleVideoError() {
  ElMessage.warning('当前视频加载失败，请检查网络或切换其他小节重试')
}

async function loadCourseTitle() {
  try {
    const { data } = await getUsersCourseList(1, 50, {})
    const list = data?.items || data?.rows || []
    const matched = list.find((item) => String(item.id) === courseId.value)
    if (matched?.title) {
      resolvedCourseTitle.value = String(matched.title)
    }
  } catch {
    // Keep route query title fallback
  }
}

async function loadVideos() {
  if (!courseId.value) {
    errorMessage.value = '缺少课程 ID，请从「我的课程」重新进入。'
    return
  }
  loading.value = true
  errorMessage.value = ''
  loadCourseTitle()
  try {
    const allItems = []
    let page = 1
    let hasNextPage = true
    while (hasNextPage && page <= 10) {
      const { data } = await getFrontVideoList(courseId.value, page, 100, {})
      if (data?.courseTitle && !resolvedCourseTitle.value) {
        resolvedCourseTitle.value = String(data.courseTitle)
      }
      const pageItems = data?.items || data?.rows || []
      allItems.push(...pageItems)
      hasNextPage = Boolean(data?.hasNext) && pageItems.length > 0
      page += 1
    }

    const sorted = allItems
      .map((item, idx) => ({
        ...item,
        id: String(item.id),
        chapterId: item.chapterId ? String(item.chapterId) : '',
        _sortOrder: Number.isFinite(Number(item.sort)) ? Number(item.sort) : idx
      }))
      .sort((a, b) => a._sortOrder - b._sortOrder)
      .map((item, idx) => ({ ...item, _index: idx + 1 }))

    videos.value = sorted
    await loadCourseProgress()
    if (sorted.length) {
      const requestedId = route.query.videoId ? String(route.query.videoId) : ''
      const initial =
        sorted.find((v) => v.id === requestedId) ||
        sorted.find((v) => v.id === lastWatchedVideoId.value) ||
        sorted[0]
      await selectVideo(initial)
    } else {
      videoStatusText.value = '该课程暂无视频小节'
    }
  } catch (err) {
    errorMessage.value = err?.message || '课程章节加载失败，请稍后重试。'
  } finally {
    loading.value = false
  }
}

function handleBeforeUnload() {
  persistCurrentProgress(true)
}

watch(courseId, () => {
  loadVideos()
})

onMounted(() => {
  document.addEventListener('fullscreenchange', handleFullscreenChange)
  window.addEventListener('beforeunload', handleBeforeUnload)
  loadVideos()
})

onBeforeUnmount(() => {
  persistCurrentProgress(true)
  clearResumeBanner()
  document.removeEventListener('fullscreenchange', handleFullscreenChange)
  window.removeEventListener('beforeunload', handleBeforeUnload)
})
</script>

<style scoped>
.learn-shell {
  min-height: 100vh;
  background: var(--claude-bg);
}
.learn-page {
  width: min(94vw, 1520px);
  margin: 0 auto;
  padding: 20px 0 48px;
  color: var(--claude-ink);
}
.learn-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--claude-border);
}
.topbar-left {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
}
.back-btn {
  flex-shrink: 0;
  color: var(--claude-muted);
  padding: 4px 0;
}
.course-title {
  margin: 0;
  font-size: clamp(18px, 2vw, 22px);
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.topbar-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  flex-shrink: 0;
}
.topbar-actions .el-button {
  margin: 0;
}
.topbar-actions .accent-btn {
  background: linear-gradient(135deg, #2563eb 0%, #4f46e5 100%);
  border-color: transparent;
  color: #ffffff;
}
.state-box {
  padding: 56px 20px;
  text-align: center;
  background: var(--claude-surface);
  border-radius: 12px;
  color: var(--claude-muted);
}
.learn-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  gap: 24px;
  align-items: start;
}
.player-column {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.video-stage {
  position: relative;
  width: 100%;
  aspect-ratio: 16 / 9;
  background: #0f1115;
  border-radius: 12px;
  overflow: hidden;
  box-shadow: 0 12px 32px rgb(17 19 23 / 10%);
}
.video-stage:fullscreen,
.video-stage.is-fullscreen {
  width: 100vw;
  height: 100vh;
  aspect-ratio: auto;
  border-radius: 0;
}
.resume-toast {
  position: absolute;
  left: 16px;
  bottom: 56px;
  z-index: 4;
  display: inline-flex;
  align-items: center;
  gap: 10px;
  padding: 8px 14px;
  border-radius: 8px;
  background: rgb(15 23 42 / 86%);
  color: #f8fafc;
  font-size: 13px;
  backdrop-filter: blur(6px);
  box-shadow: 0 6px 18px rgb(0 0 0 / 28%);
}
.resume-reset-btn {
  padding: 0;
  border: none;
  background: transparent;
  color: #60a5fa;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
}
.resume-reset-btn:hover {
  text-decoration: underline;
}
.resume-fade-enter-active,
.resume-fade-leave-active {
  transition: opacity 0.25s ease;
}
.resume-fade-enter-from,
.resume-fade-leave-to {
  opacity: 0;
}
.danmaku-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 14px;
  padding: 10px 14px;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 10px;
}
.danmaku-bar-left {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}
.danmaku-count {
  font-size: 12px;
  color: var(--claude-muted);
  font-variant-numeric: tabular-nums;
}
.danmaku-composer {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 240px;
}
.dm-style-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}
.color-dot {
  display: inline-block;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  border: 1px solid rgb(15 23 42 / 25%);
}
.dm-input {
  flex: 1;
  min-width: 0;
}
.dm-settings {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.dm-setting-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.dm-setting-label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  color: var(--claude-muted);
}
.custom-color-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
}
.custom-color-input {
  width: 22px;
  height: 22px;
  padding: 0;
  border: none;
  background: transparent;
  cursor: pointer;
}
.color-palette {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 8px;
}
.color-swatch {
  width: 26px;
  height: 26px;
  border-radius: 6px;
  border: 1.5px solid rgb(15 23 42 / 18%);
  cursor: pointer;
  transition: transform 0.15s ease, box-shadow 0.15s ease;
}
.color-swatch:hover {
  transform: scale(1.08);
}
.color-swatch.is-selected {
  box-shadow: 0 0 0 2px #2563eb;
}
.fullscreen-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.video-player {
  width: 100%;
  height: 100%;
  display: block;
  background: #000000;
}
.video-placeholder {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  color: #9ca3af;
  font-size: 14px;
  padding: 20px;
  text-align: center;
}
.placeholder-icon {
  font-size: 40px;
  opacity: 0.75;
}
.player-controls-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 10px;
}
.nav-controls,
.speed-controls {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.nav-controls .el-button {
  margin: 0;
}
.speed-label {
  font-size: 12px;
  color: var(--claude-muted);
}
.lesson-detail {
  padding: 20px 22px;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 12px;
}
.lesson-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
}
.lesson-title {
  margin: 0 0 8px;
  font-size: 18px;
  font-weight: 500;
  line-height: 1.4;
}
.lesson-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  font-size: 13px;
  color: var(--claude-muted);
  font-variant-numeric: tabular-nums;
}
.done-tag {
  padding: 2px 8px;
  border-radius: 999px;
  background: #ecfdf5;
  color: #059669;
  font-size: 12px;
  font-weight: 500;
}
.lesson-tabs {
  margin-top: 16px;
}
.note-content {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: var(--claude-sans);
  font-size: 14px;
  line-height: 1.75;
  color: var(--claude-ink);
  max-height: 360px;
  overflow-y: auto;
}
.playlist-column {
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 12px;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  max-height: calc(100vh - 140px);
  position: sticky;
  top: 76px;
}
.playlist-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 16px;
  border-bottom: 1px solid var(--claude-border);
  background: var(--claude-surface);
  font-size: 14px;
}
.playlist-count {
  font-size: 12px;
  color: var(--claude-muted);
}
.playlist-empty {
  padding: 36px 16px;
  text-align: center;
  color: var(--claude-muted);
  font-size: 13px;
}
.playlist-scroll {
  overflow-y: auto;
  padding: 8px;
}
.chapter-group + .chapter-group {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--claude-border);
}
.chapter-title {
  padding: 6px 10px;
  font-size: 12px;
  font-weight: 600;
  color: var(--claude-muted);
}
.video-row {
  width: 100%;
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 10px 12px;
  margin-bottom: 4px;
  text-align: left;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 8px;
  cursor: pointer;
  color: var(--claude-ink);
  transition: background-color 0.16s ease, border-color 0.16s ease;
}
.video-row:hover {
  background: var(--claude-surface);
}
.video-row.is-active {
  background: #eff6ff;
  border-color: #bfdbfe;
  color: #1d4ed8;
}
.row-index {
  flex-shrink: 0;
  width: 22px;
  height: 22px;
  display: grid;
  place-items: center;
  border-radius: 6px;
  background: var(--claude-surface);
  color: var(--claude-muted);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.video-row.is-active .row-index {
  background: #2563eb;
  color: #ffffff;
}
.row-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.row-title {
  font-size: 13.5px;
  line-height: 1.4;
  word-break: break-word;
}
.row-sub {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 12px;
  color: var(--claude-muted);
  font-variant-numeric: tabular-nums;
}
.row-done {
  color: #059669;
  font-weight: 500;
}

@media (max-width: 960px) {
  .learn-page {
    width: calc(100% - 24px);
    padding: 14px 0 40px;
  }
  .learn-topbar {
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
  }
  .learn-grid {
    grid-template-columns: minmax(0, 1fr);
    gap: 16px;
  }
  .playlist-column {
    position: static;
    max-height: 420px;
  }
  .lesson-detail {
    padding: 16px;
  }
  .player-controls-bar {
    padding: 10px 12px;
  }
}
</style>
