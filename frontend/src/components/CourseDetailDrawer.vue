<template>
  <el-drawer
    :model-value="visible"
    title="课程简介"
    size="520px"
    class="course-detail-drawer"
    append-to-body
    @close="$emit('close')"
  >
    <div v-if="course" class="drawer-layout">
      <div class="drawer-content">
        <div class="cover">
          <el-image class="cover-image" :src="resolveCourseCover(course)" fit="cover" alt="">
            <template #error>
              <div class="cover-fallback" aria-hidden="true">
                <el-icon><Reading /></el-icon>
              </div>
            </template>
          </el-image>
        </div>
        <div class="pills">
          <span v-if="subjectMeta.parentTitle" class="yj-pill yj-pill--accent">{{ subjectMeta.parentTitle }}</span>
          <span v-if="subjectMeta.childTitle" class="yj-pill yj-pill--accent">{{ subjectMeta.childTitle }}</span>
          <span v-if="owned" class="yj-pill yj-pill--teal">已开通</span>
        </div>
        <h3>{{ course.title }}</h3>
        <ul class="course-meta">
          <li>{{ course.lessonNum || 0 }} 课时</li>
          <li>约 {{ formatDurationMinutes(course.duration) }} 分钟</li>
          <li>更新于 {{ formatDate(course.gmtModified) }}</li>
        </ul>
        <section class="intro">
          <h4>课程简介</h4>
          <p>{{ stripHtml(course.description) || '暂无课程简介' }}</p>
        </section>
      </div>
      <footer class="drawer-actions">
        <template v-if="owned">
          <el-button type="primary" @click="openExternalCourse">开始学习</el-button>
          <el-button class="accent-btn" @click="goTeachingAssistant">智能助教</el-button>
        </template>
        <template v-else>
          <el-button type="primary" @click="showUnavailable">立即报名</el-button>
          <el-button @click="showUnavailable">收藏课程</el-button>
        </template>
      </footer>
    </div>
  </el-drawer>
</template>

<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Reading } from '@element-plus/icons-vue'
import {
  findSubjectMeta,
  formatDurationMinutes,
  resolveCourseCover,
  stripHtml
} from '@/constants/subjects'
import { parseTime } from '@/utils'

const props = defineProps({
  visible: { type: Boolean, default: false },
  course: { type: Object, default: null },
  owned: { type: Boolean, default: false }
})

const emit = defineEmits(['close'])
const router = useRouter()

const subjectMeta = computed(() => {
  if (!props.course) return { parentTitle: '', childTitle: '' }
  const { parentTitle, childTitle } = findSubjectMeta(props.course.subjectParentId, props.course.subjectId)
  return {
    parentTitle: parentTitle || props.course.parentTitle,
    childTitle: childTitle || props.course.childTitle
  }
})

function formatDate(value) {
  const date = typeof value === 'string' && value.match(/^\d{4}-\d{2}-\d{2}/)
  const formatted = date ? date[0] : parseTime(value, '{y}-{m}-{d}')
  return formatted && !formatted.includes('NaN') ? formatted : '-'
}

function openExternalCourse() {
  if (!props.course?.id) return
  emit('close')
  router.push({
    path: `/learn/${encodeURIComponent(String(props.course.id))}`,
    query: { title: props.course.title || '课程学习' }
  })
}

function goTeachingAssistant() {
  emit('close')
  router.push('/chat')
}

function showUnavailable() {
  ElMessage.info('当前功能暂未接入对应接口，敬请期待')
}
</script>

<style>
.course-detail-drawer.el-drawer {
  max-width: 100%;
  padding-top: env(safe-area-inset-top);
  padding-right: env(safe-area-inset-right);
}

.course-detail-drawer .el-drawer__body {
  min-height: 0;
  padding: 0;
}
</style>

<style scoped>
.drawer-layout { overflow-wrap: anywhere; display: flex; flex-direction: column; height: 100%; }
.drawer-content { flex: 1; min-height: 0; overflow: auto; padding: 24px 28px 32px; }
.cover {
  position: relative;
  padding-top: 56.25%;
  overflow: hidden;
  border-radius: 8px;
  background: var(--claude-surface);
}
.cover-image, .cover > .cover-fallback { position: absolute; inset: 0; width: 100%; height: 100%; }
.cover-fallback { display: grid; place-items: center; height: 100%; font-size: 32px; color: var(--claude-muted); }
.pills { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 20px; }
h3 { font-family: var(--claude-serif); margin: 12px 0; color: var(--claude-ink); font-size: 24px; line-height: 1.4; overflow-wrap: anywhere; }
.course-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  margin: 0;
  padding: 0;
  list-style: none;
  color: var(--claude-muted);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
.course-meta li + li::before { content: '·'; margin-right: 12px; }
.intro { margin-top: 24px; padding-top: 20px; border-top: 1px solid var(--claude-border); }
.intro h4 { margin: 0 0 10px; font-size: 16px; color: var(--claude-ink); }
.intro p { margin: 0; font-size: 14px; line-height: 1.8; color: var(--claude-muted); overflow-wrap: anywhere; }
.drawer-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  padding: 16px 28px calc(16px + env(safe-area-inset-bottom));
  border-top: 1px solid var(--claude-border);
  background: var(--claude-surface);
}
.drawer-actions .el-button { margin: 0; }
.drawer-actions .accent-btn {
  background: linear-gradient(135deg, #2563eb 0%, #4f46e5 100%);
  border-color: transparent;
  color: #ffffff;
  box-shadow: 0 4px 14px rgb(37 99 235 / 24%);
}
.drawer-actions .accent-btn:not(.is-disabled):hover,
.drawer-actions .accent-btn:not(.is-disabled):focus,
.drawer-actions .accent-btn:not(.is-disabled):active {
  background: linear-gradient(135deg, #1d4ed8 0%, #4338ca 100%);
  border-color: transparent;
  color: #ffffff;
  box-shadow: 0 6px 18px rgb(37 99 235 / 34%);
}
@media (max-width: 520px) {
  .drawer-content, .drawer-actions { padding-right: 20px; padding-left: 20px; }
}
</style>
