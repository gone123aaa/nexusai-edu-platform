<template>
  <div v-if="enabled" class="danmaku-overlay" :class="{ 'is-paused': paused }" aria-hidden="true">
    <span
      v-for="dm in activeItems"
      :key="dm._uid"
      class="danmaku-item"
      :class="[`mode-${dm.mode}`, { 'is-self': dm.isSelf }]"
      :style="itemStyle(dm)"
      @animationend="removeItem(dm._uid)"
    >
      {{ dm.content }}
    </span>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'

const props = defineProps({
  items: { type: Array, default: () => [] },
  enabled: { type: Boolean, default: true },
  paused: { type: Boolean, default: false },
  playbackRate: { type: Number, default: 1 }
})

const SCROLL_LANES = 8
const FIXED_LANES = 4
const LANE_HEIGHT = 32

const activeItems = ref([])
let lastTime = -1
let uidSeed = 0
const firedIds = new Set()
const laneBusyUntil = {
  scroll: new Array(SCROLL_LANES).fill(0),
  top: new Array(FIXED_LANES).fill(0),
  bottom: new Array(FIXED_LANES).fill(0)
}

function pickLane(mode) {
  const lanes = laneBusyUntil[mode] || laneBusyUntil.scroll
  const now = performance.now()
  let bestIdx = 0
  let earliest = lanes[0]
  for (let i = 0; i < lanes.length; i++) {
    if (lanes[i] <= now) {
      bestIdx = i
      break
    }
    if (lanes[i] < earliest) {
      earliest = lanes[i]
      bestIdx = i
    }
  }
  const holdMs = mode === 'scroll' ? 2400 : 4000
  lanes[bestIdx] = now + holdMs
  return bestIdx
}

function spawn(dm, isSelf = false) {
  if (!props.enabled || !dm?.content) return
  const mode = ['scroll', 'top', 'bottom'].includes(dm.mode) ? dm.mode : 'scroll'
  const lane = pickLane(mode)
  const rate = Math.max(0.5, Number(props.playbackRate) || 1)
  const durationSec = mode === 'scroll' ? Number((8.5 / rate).toFixed(2)) : 4
  const uid = `dm-${++uidSeed}`

  activeItems.value.push({
    _uid: uid,
    content: dm.content,
    color: dm.color || '#FFFFFF',
    mode,
    lane,
    durationSec,
    isSelf
  })

  // Guard cap so extreme bursts never degrade FPS
  if (activeItems.value.length > 60) {
    activeItems.value.shift()
  }
}

function removeItem(uid) {
  const idx = activeItems.value.findIndex((item) => item._uid === uid)
  if (idx !== -1) {
    activeItems.value.splice(idx, 1)
  }
}

function itemStyle(dm) {
  const base = {
    color: dm.color,
    animationDuration: `${dm.durationSec}s`
  }
  if (dm.mode === 'bottom') {
    base.bottom = `${12 + dm.lane * LANE_HEIGHT}px`
  } else {
    base.top = `${12 + dm.lane * LANE_HEIGHT}px`
  }
  return base
}

function syncTime(currentTime) {
  if (!props.enabled) {
    lastTime = currentTime
    return
  }
  const now = Number(currentTime) || 0
  if (lastTime < 0) {
    lastTime = Math.max(0, now - 0.5)
  }
  // If user jumped forward/backward significantly, reset window without flooding
  if (now < lastTime - 0.5 || now - lastTime > 2.5) {
    reset(now)
    return
  }
  for (const dm of props.items) {
    const t = Number(dm.timeSeconds) || 0
    if (t >= lastTime && t <= now && !firedIds.has(dm.id)) {
      firedIds.add(dm.id)
      spawn(dm, false)
    }
  }
  lastTime = now
}

function reset(currentTime = 0) {
  activeItems.value = []
  firedIds.clear()
  lastTime = Math.max(0, Number(currentTime) || 0)
  laneBusyUntil.scroll.fill(0)
  laneBusyUntil.top.fill(0)
  laneBusyUntil.bottom.fill(0)
}

function pushImmediate(dm) {
  if (dm?.id) {
    firedIds.add(dm.id)
  }
  spawn(dm, true)
}

watch(
  () => props.enabled,
  (val) => {
    if (!val) {
      activeItems.value = []
    }
  }
)

defineExpose({ syncTime, reset, pushImmediate })
</script>

<style scoped>
.danmaku-overlay {
  position: absolute;
  inset: 0 0 44px 0;
  container-type: inline-size;
  pointer-events: none;
  overflow: hidden;
  z-index: 2;
  user-select: none;
}
.danmaku-item {
  position: absolute;
  white-space: nowrap;
  font-size: 18px;
  font-weight: 600;
  line-height: 1.3;
  letter-spacing: 0.01em;
  text-shadow:
    1px 1px 2px rgb(0 0 0 / 88%),
    -1px -1px 2px rgb(0 0 0 / 65%),
    0 0 4px rgb(0 0 0 / 75%);
  will-change: transform, opacity;
}
.danmaku-item.is-self {
  padding: 1px 8px;
  border: 1.5px solid rgb(255 255 255 / 85%);
  border-radius: 4px;
  background: rgb(0 0 0 / 28%);
}
.danmaku-item.mode-scroll {
  left: 100%;
  animation-name: dm-scroll;
  animation-timing-function: linear;
  animation-fill-mode: forwards;
}
.danmaku-item.mode-top,
.danmaku-item.mode-bottom {
  left: 50%;
  transform: translateX(-50%);
  animation-name: dm-fixed;
  animation-timing-function: ease-in-out;
  animation-fill-mode: forwards;
}
.danmaku-overlay.is-paused .danmaku-item {
  animation-play-state: paused;
}

@keyframes dm-scroll {
  from {
    transform: translate3d(0, 0, 0);
  }
  to {
    transform: translate3d(calc(-100% - 100cqw), 0, 0);
  }
}

@keyframes dm-fixed {
  0% {
    opacity: 0;
  }
  8% {
    opacity: 1;
  }
  92% {
    opacity: 1;
  }
  100% {
    opacity: 0;
  }
}

@media (max-width: 760px) {
  .danmaku-item {
    font-size: 14px;
  }
}
</style>
