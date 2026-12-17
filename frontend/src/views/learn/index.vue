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
          <el-button
            class="accent-btn"
            size="small"
            @click="rightPanelTab = rightPanelTab === 'tutor' ? 'catalog' : 'tutor'"
          >
            {{ rightPanelTab === 'tutor' ? '返回目录' : '智能助教' }}
          </el-button>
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
          <div
            ref="stageRef"
            class="video-stage"
            :class="{ 'is-fullscreen': isFullscreen, 'is-paused': isVideoPaused }"
            @contextmenu.prevent
          >
            <video
              v-if="activeVideoUrl"
              ref="videoRef"
              :key="activeVideoUrl"
              class="video-source-hidden"
              :src="activeVideoUrl"
              playsinline
              webkit-playsinline="true"
              preload="auto"
              referrerpolicy="no-referrer"
              controlslist="nodownload noplaybackrate noremoteplayback"
              disablepictureinpicture
              disableremoteplayback
              @contextmenu.prevent
              @loadedmetadata="handleLoadedMetadata"
              @loadeddata="drawVideoFrame"
              @canplay="drawVideoFrame"
              @timeupdate="handleTimeUpdate"
              @play="handleVideoPlay"
              @playing="handleVideoPlaying"
              @waiting="handleVideoWaiting"
              @seeking="handleVideoSeeking"
              @pause="handleVideoPause"
              @seeked="handleVideoSeeked"
              @ended="handleVideoEnded"
              @error="handleVideoError"
            />
            <canvas
              v-if="activeVideoUrl"
              ref="canvasRef"
              class="video-canvas"
              @contextmenu.prevent
            />
            <div v-else class="video-placeholder">
              <el-icon class="placeholder-icon"><VideoPlay /></el-icon>
              <p>{{ videoStatusText }}</p>
            </div>

            <div
              v-if="activeVideoUrl"
              class="video-click-shield"
              @click="togglePlay"
              @dblclick="toggleFullscreen"
              @contextmenu.prevent
            >
              <button
                v-if="isVideoPaused"
                type="button"
                class="center-play-btn"
                aria-label="播放视频"
                @click.stop="togglePlay"
              >
                <el-icon><VideoPlay /></el-icon>
              </button>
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

            <div v-if="activeVideoUrl" class="custom-controls" @click.stop>
              <div class="seek-row">
                <input
                  type="range"
                  class="seek-slider"
                  min="0"
                  :max="videoDuration || 0"
                  step="0.1"
                  :value="currentTime"
                  :style="{ '--seek-pct': `${seekPercent}%` }"
                  aria-label="播放进度"
                  @input="handleSeekInput"
                  @change="handleSeekCommit"
                >
              </div>
              <div class="ctrl-row">
                <div class="ctrl-left">
                  <button
                    type="button"
                    class="ctrl-btn"
                    :aria-label="isVideoPaused ? '播放' : '暂停'"
                    @click="togglePlay"
                  >
                    <el-icon><VideoPlay v-if="isVideoPaused" /><VideoPause v-else /></el-icon>
                  </button>
                  <span class="ctrl-time">
                    {{ formatVideoDuration(currentTime) }} / {{ formatVideoDuration(videoDuration) }}
                  </span>
                </div>
                <div class="ctrl-right">
                  <button
                    type="button"
                    class="ctrl-btn ctrl-text-btn"
                    title="切换倍速"
                    @click="cyclePlaybackRate"
                  >
                    {{ playbackRate }}x
                  </button>
                  <div class="volume-wrap">
                    <button
                      type="button"
                      class="ctrl-btn"
                      :aria-label="isMuted ? '取消静音' : '静音'"
                      @click="toggleMute"
                    >
                      <el-icon><Mute v-if="isMuted || volume === 0" /><Microphone v-else /></el-icon>
                    </button>
                    <input
                      type="range"
                      class="volume-slider"
                      min="0"
                      max="1"
                      step="0.05"
                      :value="isMuted ? 0 : volume"
                      aria-label="音量"
                      @input="handleVolumeInput"
                    >
                  </div>
                  <button
                    type="button"
                    class="ctrl-btn"
                    :aria-label="isFullscreen ? '退出全屏' : '全屏'"
                    @click="toggleFullscreen"
                  >
                    <el-icon><FullScreen /></el-icon>
                  </button>
                </div>
              </div>
            </div>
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
                  <span v-if="effectiveVideoProgress(activeVideo) > 0 || activeVideo.progress !== null && activeVideo.progress !== undefined">
                    学习进度 {{ formatProgress(effectiveVideoProgress(activeVideo)) }}%
                  </span>
                  <span v-if="effectiveVideoProgress(activeVideo) >= 80" class="done-tag">已学完</span>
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

        <aside
          class="playlist-column"
          :class="{ 'is-tutor': rightPanelTab === 'tutor' }"
          aria-label="课程目录与智能助教"
        >
          <div class="right-panel-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              class="panel-tab"
              :aria-selected="rightPanelTab === 'catalog'"
              :class="{ 'is-active': rightPanelTab === 'catalog' }"
              @click="rightPanelTab = 'catalog'"
            >
              <span>课程目录</span>
              <span class="tab-count">{{ videos.length }}</span>
            </button>
            <button
              type="button"
              role="tab"
              class="panel-tab"
              :aria-selected="rightPanelTab === 'tutor'"
              :class="{ 'is-active': rightPanelTab === 'tutor' }"
              @click="rightPanelTab = 'tutor'"
            >
              <span>智能助教</span>
              <span class="tab-badge">边看边问</span>
            </button>
          </div>

          <div v-show="rightPanelTab === 'catalog'" class="catalog-pane">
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
                      <span v-if="effectiveVideoProgress(video) >= 80" class="row-done">已完成</span>
                      <span v-else-if="effectiveVideoProgress(video) > 0">
                        {{ formatProgress(effectiveVideoProgress(video)) }}%
                      </span>
                    </span>
                  </span>
                </button>
              </div>
            </div>
          </div>

          <video-tutor-panel
            v-show="rightPanelTab === 'tutor'"
            :course-id="courseId"
            :video="activeVideo"
          />
        </aside>
      </section>
    </main>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft, FullScreen, Microphone, Mute, VideoPause, VideoPlay } from '@element-plus/icons-vue'
import SiteHeader from '@/components/SiteHeader.vue'
import DanmakuOverlay from './components/DanmakuOverlay.vue'
import VideoTutorPanel from './components/VideoTutorPanel.vue'
import { getFrontVideoList, getPlayAuth, getUsersCourseList } from '@/api/mbz'
import {
  getCourseProgress,
  getVideoDanmaku,
  reportStudyHeartbeat,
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
const STUDY_HEARTBEAT_INTERVAL_MS = 15000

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
const rightPanelTab = ref('catalog')
const videoRef = ref(null)
const canvasRef = ref(null)
const stageRef = ref(null)
const danmakuRef = ref(null)
let renderRafId = null
let renderVfcId = null
let renderVfcVideo = null

// Custom player controls state
const isFullscreen = ref(false)
const currentTime = ref(0)
const videoDuration = ref(0)
const volume = ref(1)
const isMuted = ref(false)
const isSeeking = ref(false)

const seekPercent = computed(() => {
  if (!videoDuration.value || videoDuration.value <= 0) return 0
  return Math.min(100, Math.max(0, (currentTime.value / videoDuration.value) * 100))
})

// Resume playback state
const progressMap = ref({})
const lastWatchedVideoId = ref('')
const pendingResumeSeconds = ref(0)
const resumeBanner = ref(null)
let resumeBannerTimer = null
let lastSavedAt = 0

// Study time heartbeat state (D-36: only count playing + visible wall-clock seconds)
let studyTickStartMs = null
let pendingStudyMs = 0
let studyHeartbeatTimer = null
let studyHeartbeatInFlight = false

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

function effectiveVideoProgress(video) {
  if (!video) return 0
  const remote = Number(video.progress)
  const local = Number(progressMap.value[video.id]?.maxProgress)
  const remotePct = Number.isFinite(remote) ? remote : 0
  const localPct = Number.isFinite(local) ? local : 0
  return Math.min(100, Math.max(0, remotePct, localPct))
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

function writeLocalProgress(cid, videoId, positionSeconds, durationSeconds, maxProgress = 0) {
  try {
    const cache = readLocalProgress(cid)
    const prevMax = Number(cache.items?.[String(videoId)]?.maxProgress || 0)
    cache.lastVideoId = String(videoId)
    cache.items[String(videoId)] = {
      positionSeconds: Number(positionSeconds) || 0,
      durationSeconds: Number(durationSeconds) || 0,
      maxProgress: Math.max(prevMax, Number(maxProgress) || 0),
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
      const pos = Number(item.positionSeconds) || 0
      const dur = Number(item.durationSeconds) || 0
      const storedMax = Number(item.maxProgress)
      const fallbackMax = dur > 0 && pos > 0 ? Math.min(100, (pos / dur) * 100) : 0
      const prevMax = Number(merged[String(item.videoId)]?.maxProgress || 0)
      merged[String(item.videoId)] = {
        positionSeconds: pos,
        durationSeconds: dur,
        maxProgress: Math.max(
          prevMax,
          Number.isFinite(storedMax) ? storedMax : 0,
          fallbackMax
        )
      }
    }
  } catch {
    // Fall back to localStorage progress when backend is unreachable
  }

  progressMap.value = merged
  lastWatchedVideoId.value = latestId
}

function persistCurrentProgress(force = false, overridePosition = null, completed = false) {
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
  const currentPct = completed
    ? 100
    : dur > 0 && pos > 0
      ? Math.min(100, (pos / dur) * 100)
      : 0
  const prevMax = Number(progressMap.value[video.id]?.maxProgress || 0)
  const nextMax = Number(Math.max(prevMax, currentPct).toFixed(2))

  lastSavedAt = now
  progressMap.value = {
    ...progressMap.value,
    [video.id]: { positionSeconds: pos, durationSeconds: dur, maxProgress: nextMax }
  }
  lastWatchedVideoId.value = video.id
  writeLocalProgress(courseId.value, video.id, pos, dur, nextMax)

  saveVideoProgress({
    courseId: courseId.value,
    videoId: video.id,
    positionSeconds: pos,
    durationSeconds: dur,
    completed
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
  currentTime.value = 0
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

function togglePlay() {
  const el = videoRef.value
  if (!el) return
  if (el.paused) {
    el.play().catch(() => {})
  } else {
    el.pause()
  }
}

function handleSeekInput(event) {
  isSeeking.value = true
  currentTime.value = Number(event.target.value) || 0
}

function handleSeekCommit(event) {
  const target = Number(event.target.value) || 0
  isSeeking.value = false
  currentTime.value = target
  if (videoRef.value) {
    videoRef.value.currentTime = target
  }
}

function toggleMute() {
  const el = videoRef.value
  if (!el) return
  isMuted.value = !isMuted.value
  el.muted = isMuted.value
  if (!isMuted.value && volume.value === 0) {
    volume.value = 0.7
    el.volume = 0.7
  }
}

function handleVolumeInput(event) {
  const val = Math.min(1, Math.max(0, Number(event.target.value) || 0))
  volume.value = val
  isMuted.value = val === 0
  if (videoRef.value) {
    videoRef.value.volume = val
    videoRef.value.muted = isMuted.value
  }
}

function cyclePlaybackRate() {
  const rates = [1, 1.25, 1.5, 2]
  const idx = rates.indexOf(Number(playbackRate.value))
  playbackRate.value = rates[(idx + 1) % rates.length]
  applyPlaybackRate()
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

function drawVideoFrame() {
  const video = videoRef.value
  const canvas = canvasRef.value
  if (!video || !canvas || video.readyState < 2 || !video.videoWidth || !video.videoHeight) {
    return
  }
  if (canvas.width !== video.videoWidth || canvas.height !== video.videoHeight) {
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
  }
  const ctx = canvas.getContext('2d')
  if (ctx) {
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
  }
}

function clearCanvasFrame() {
  const canvas = canvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')
  if (ctx) {
    ctx.clearRect(0, 0, canvas.width, canvas.height)
  }
}

function stopRenderLoop() {
  if (renderRafId !== null) {
    cancelAnimationFrame(renderRafId)
    renderRafId = null
  }
  if (renderVfcId !== null && renderVfcVideo?.cancelVideoFrameCallback) {
    try {
      renderVfcVideo.cancelVideoFrameCallback(renderVfcId)
    } catch {
      // Ignore if video detached
    }
  }
  renderVfcId = null
  renderVfcVideo = null
}

function startRenderLoop() {
  stopRenderLoop()
  const video = videoRef.value
  if (!video) return

  if (typeof video.requestVideoFrameCallback === 'function') {
    renderVfcVideo = video
    const stepVfc = () => {
      drawVideoFrame()
      if (videoRef.value === video && !video.paused && !video.ended) {
        renderVfcId = video.requestVideoFrameCallback(stepVfc)
      } else {
        renderVfcId = null
        renderVfcVideo = null
      }
    }
    renderVfcId = video.requestVideoFrameCallback(stepVfc)
    return
  }

  const stepRaf = () => {
    drawVideoFrame()
    if (videoRef.value === video && !video.paused && !video.ended) {
      renderRafId = requestAnimationFrame(stepRaf)
    } else {
      renderRafId = null
    }
  }
  renderRafId = requestAnimationFrame(stepRaf)
}

function accumulateStudyElapsed() {
  if (studyTickStartMs === null) return
  const now = Date.now()
  const delta = Math.max(0, now - studyTickStartMs)
  // Guard against abnormal clock jumps or tab sleep spikes
  pendingStudyMs = Math.min(60000, pendingStudyMs + Math.min(delta, 60000))
  studyTickStartMs = now
}

function startStudyTracking() {
  const video = videoRef.value
  if (!video || video.paused || video.ended || document.visibilityState !== 'visible') {
    return
  }
  if (studyTickStartMs === null) {
    studyTickStartMs = Date.now()
  }
  if (studyHeartbeatTimer === null) {
    studyHeartbeatTimer = setInterval(() => {
      flushStudyHeartbeat({ force: false })
    }, STUDY_HEARTBEAT_INTERVAL_MS)
  }
}

function pauseStudyTracking() {
  accumulateStudyElapsed()
  studyTickStartMs = null
  if (studyHeartbeatTimer !== null) {
    clearInterval(studyHeartbeatTimer)
    studyHeartbeatTimer = null
  }
}

function flushStudyHeartbeat({ force = false } = {}) {
  const video = activeVideo.value
  if (!video || !courseId.value) return

  accumulateStudyElapsed()
  const wholeSeconds = Math.floor(pendingStudyMs / 1000)
  if (!force && wholeSeconds < 15) return
  if (wholeSeconds < 1) {
    if (force) pendingStudyMs = 0
    return
  }

  const sendSeconds = Math.min(60, wholeSeconds)
  const targetCourseId = courseId.value
  const targetVideoId = video.id

  if (force) {
    pendingStudyMs = 0
    reportStudyHeartbeat({
      courseId: targetCourseId,
      videoId: targetVideoId,
      seconds: sendSeconds
    }).catch(() => {
      // Fail silently per D-36
    })
    return
  }

  if (studyHeartbeatInFlight) return
  studyHeartbeatInFlight = true
  reportStudyHeartbeat({
    courseId: targetCourseId,
    videoId: targetVideoId,
    seconds: sendSeconds
  })
    .then(() => {
      pendingStudyMs = Math.max(0, pendingStudyMs - sendSeconds * 1000)
    })
    .catch(() => {
      // Fail silently without retry or playback interruption
    })
    .finally(() => {
      studyHeartbeatInFlight = false
    })
}

function handleVisibilityChange() {
  if (document.visibilityState === 'visible') {
    startStudyTracking()
  } else {
    pauseStudyTracking()
  }
}

async function selectVideo(video) {
  if (!video) return
  if (activeVideo.value && activeVideo.value.id !== video.id) {
    pauseStudyTracking()
    flushStudyHeartbeat({ force: true })
    persistCurrentProgress(true)
  }

  stopRenderLoop()
  clearCanvasFrame()
  clearResumeBanner()
  activeVideo.value = video
  activeNoteTab.value = video.summary ? 'summary' : 'document'
  videoStatusText.value = '正在加载视频地址...'
  activeVideoUrl.value = ''
  isVideoPaused.value = true
  currentTime.value = 0
  videoDuration.value = Number(video.duration) || 0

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
  el.volume = volume.value
  el.muted = isMuted.value
  if (Number.isFinite(el.duration) && el.duration > 0) {
    videoDuration.value = el.duration
  }
  const target = pendingResumeSeconds.value
  if (target >= 3 && (!el.duration || el.duration - target > 5)) {
    el.currentTime = target
    currentTime.value = target
    danmakuRef.value?.reset(target)
    showResumeBanner(target)
  }
  pendingResumeSeconds.value = 0
}

function handleTimeUpdate() {
  const el = videoRef.value
  if (!el) return
  if (!isSeeking.value) {
    currentTime.value = Number(el.currentTime) || 0
  }
  danmakuRef.value?.syncTime(el.currentTime)
  persistCurrentProgress(false)
}

function handleVideoPlay() {
  isVideoPaused.value = false
  drawVideoFrame()
  startRenderLoop()
}

function handleVideoPlaying() {
  isVideoPaused.value = false
  startStudyTracking()
}

function handleVideoWaiting() {
  pauseStudyTracking()
}

function handleVideoSeeking() {
  pauseStudyTracking()
}

function handleVideoPause() {
  isVideoPaused.value = true
  pauseStudyTracking()
  stopRenderLoop()
  drawVideoFrame()
  persistCurrentProgress(true)
}

function handleVideoSeeked() {
  const el = videoRef.value
  if (!el) return
  drawVideoFrame()
  danmakuRef.value?.reset(el.currentTime)
  persistCurrentProgress(true)
  if (!el.paused && !el.ended) {
    startStudyTracking()
  }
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
  pauseStudyTracking()
  flushStudyHeartbeat({ force: true })
  stopRenderLoop()
  persistCurrentProgress(true, 0, true)
  if (autoAdvance.value && hasNext.value) {
    playRelative(1)
  }
}

function handleVideoError() {
  pauseStudyTracking()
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
  pauseStudyTracking()
  flushStudyHeartbeat({ force: true })
  persistCurrentProgress(true)
}

watch(courseId, () => {
  loadVideos()
})

onMounted(() => {
  document.addEventListener('fullscreenchange', handleFullscreenChange)
  document.addEventListener('visibilitychange', handleVisibilityChange)
  window.addEventListener('beforeunload', handleBeforeUnload)
  loadVideos()
})

onBeforeUnmount(() => {
  pauseStudyTracking()
  flushStudyHeartbeat({ force: true })
  stopRenderLoop()
  persistCurrentProgress(true)
  clearResumeBanner()
  document.removeEventListener('fullscreenchange', handleFullscreenChange)
  document.removeEventListener('visibilitychange', handleVisibilityChange)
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
  grid-template-columns: minmax(0, 1fr) clamp(260px, 25vw, 360px);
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
@media (min-width: 961px) {
  .video-stage:not(:fullscreen):not(.is-fullscreen) {
    max-height: max(260px, calc(100dvh - 232px));
  }
}
.video-stage:fullscreen,
.video-stage.is-fullscreen {
  width: 100vw;
  height: 100vh;
  height: 100dvh;
  aspect-ratio: auto;
  border-radius: 0;
}
.resume-toast {
  position: absolute;
  left: 16px;
  bottom: 68px;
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
.video-source-hidden {
  position: fixed;
  left: -9999px;
  top: -9999px;
  width: 1px;
  height: 1px;
  opacity: 0.001;
  pointer-events: none;
  user-select: none;
}
.video-canvas {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: contain;
  background: #000000;
  pointer-events: none;
  user-select: none;
}
.video-click-shield {
  position: absolute;
  inset: 0;
  z-index: 1;
  display: grid;
  place-items: center;
  cursor: pointer;
  user-select: none;
}
.center-play-btn {
  display: grid;
  place-items: center;
  width: 64px;
  height: 64px;
  border-radius: 50%;
  border: 2px solid rgb(255 255 255 / 72%);
  background: rgb(15 23 42 / 58%);
  color: #ffffff;
  font-size: 32px;
  cursor: pointer;
  backdrop-filter: blur(4px);
  transition: transform 0.16s ease, background-color 0.16s ease;
}
.center-play-btn:hover {
  transform: scale(1.06);
  background: rgb(37 99 235 / 82%);
}
.custom-controls {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 5;
  padding: 20px 14px 10px;
  background: linear-gradient(180deg, transparent 0%, rgb(0 0 0 / 78%) 100%);
  opacity: 0;
  transition: opacity 0.2s ease;
}
.video-stage:hover .custom-controls,
.video-stage:focus-within .custom-controls,
.video-stage.is-paused .custom-controls {
  opacity: 1;
}
.seek-row {
  display: flex;
  align-items: center;
  margin-bottom: 6px;
}
.seek-slider {
  width: 100%;
  height: 5px;
  margin: 0;
  appearance: none;
  border-radius: 999px;
  background: linear-gradient(
    to right,
    #3b82f6 0%,
    #3b82f6 var(--seek-pct, 0%),
    rgb(255 255 255 / 32%) var(--seek-pct, 0%),
    rgb(255 255 255 / 32%) 100%
  );
  cursor: pointer;
  outline: none;
}
.seek-slider::-webkit-slider-thumb {
  appearance: none;
  width: 13px;
  height: 13px;
  border-radius: 50%;
  background: #ffffff;
  box-shadow: 0 0 4px rgb(0 0 0 / 45%);
  cursor: pointer;
}
.ctrl-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.ctrl-left,
.ctrl-right {
  display: flex;
  align-items: center;
  gap: 10px;
}
.ctrl-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 28px;
  min-width: 28px;
  padding: 0 4px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: #f8fafc;
  font-size: 18px;
  cursor: pointer;
  transition: background-color 0.15s ease, color 0.15s ease;
}
.ctrl-btn:hover {
  background: rgb(255 255 255 / 16%);
  color: #ffffff;
}
.ctrl-text-btn {
  font-size: 12px;
  font-weight: 600;
  padding: 0 8px;
}
.ctrl-time {
  color: #e2e8f0;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  user-select: none;
}
.volume-wrap {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.volume-slider {
  width: 64px;
  height: 4px;
  accent-color: #3b82f6;
  cursor: pointer;
}
@media (max-width: 480px) {
  .custom-controls { padding: 12px 6px 4px; }
  .ctrl-row, .ctrl-left, .ctrl-right, .volume-wrap { gap: 3px; }
  .ctrl-row { flex-wrap: wrap; }
  .ctrl-right { margin-left: auto; }
  .ctrl-time { font-size: 11px; }
  .ctrl-text-btn { padding: 0 3px; }
  .volume-slider { width: clamp(32px, 10vw, 48px); }
}
@media (hover: none) {
  .seek-slider, .volume-slider {
    box-sizing: content-box;
    border-block: 9px solid transparent;
    background-clip: padding-box;
  }
  .ctrl-btn { min-width: 36px; height: 38px; }
  .seek-row { margin-bottom: 0; }
  .custom-controls {
    opacity: 1;
  }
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
  max-height: max(260px, calc(100dvh - 140px));
  position: sticky;
  top: 76px;
}
.playlist-column.is-tutor {
  height: max(500px, calc(100dvh - 140px));
}
.right-panel-tabs {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  border-bottom: 1px solid var(--claude-border);
  background: var(--claude-surface);
  flex-shrink: 0;
}
.panel-tab {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 12px 10px;
  border: none;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--claude-muted);
  font-size: 13.5px;
  font-weight: 500;
  cursor: pointer;
  transition: color 0.16s ease, border-color 0.16s ease, background-color 0.16s ease;
}
.panel-tab:hover {
  color: var(--claude-ink);
}
.panel-tab.is-active {
  color: #2563eb;
  border-bottom-color: #2563eb;
  background: var(--claude-card);
  font-weight: 600;
}
.tab-count {
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--claude-surface);
  color: var(--claude-muted);
  font-size: 11.5px;
  font-variant-numeric: tabular-nums;
}
.tab-badge {
  padding: 1px 6px;
  border-radius: 999px;
  background: #eff6ff;
  color: #2563eb;
  font-size: 11px;
  font-weight: 500;
}
.catalog-pane {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  overflow: hidden;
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
    width: calc(100% - 2 * var(--page-gutter));
    padding: 14px 0 calc(40px + env(safe-area-inset-bottom));
  }
  .topbar-left { max-width: 100%; }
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
  .playlist-column.is-tutor {
    height: 520px;
    max-height: 520px;
  }
  .lesson-detail {
    padding: 16px;
  }
  .player-controls-bar {
    padding: 10px 12px;
  }
}
</style>
