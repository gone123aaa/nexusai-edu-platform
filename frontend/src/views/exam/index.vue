<template>
  <div>
    <site-header />
    <main class="exam-page">
      <header class="yj-heading">
        <div class="heading-left">
          <button type="button" class="breadcrumb" @click="router.push('/ucenter')">
            <span aria-hidden="true">‹</span> 返回个人中心
          </button>
          <h1>章节考试</h1>
        </div>
        <div class="actions">
          <el-button @click="router.push('/exam/history')">考试记录</el-button>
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
            @click="courseId = String(course.id)"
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

      <section class="panel exam-footer">
        <ul class="exam-rules">
          <li>题型：20 道不定项 + 5 道论述 + 1 道代码填空 + 1 道场景分析</li>
          <li>每日考试限额 1 次，每次重新出题，不复用历史题</li>
          <li>主观题由 AI 批改，异常时标记待人工复核</li>
        </ul>
        <div class="actions">
          <el-button type="primary" :loading="starting" :disabled="!courseId" @click="start">
            开始考试
          </el-button>
        </div>
      </section>
    </main>

    <ProgressModal
      v-model="progressVisible"
      scene="exam"
      title="正在生成章节试卷"
      summary="章节考试 · 共 27 题"
    />

    <GenerateErrorModal
      v-model="errorVisible"
      scene="exam"
      :message="errorMessage"
    />
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'

import SiteHeader from '@/components/SiteHeader.vue'
import { getUsersCourseList } from '@/api/mbz'
import { startChapterExam } from '@/api/practice'
import { resolveCourseCover } from '@/constants/subjects'
import ProgressModal from '@/views/practice/components/ProgressModal.vue'
import GenerateErrorModal from '@/views/practice/components/GenerateErrorModal.vue'
import { GENERATE_BUSY_MESSAGE, hasQuestions, resolveErrorMessage } from '@/views/practice/components/generateError'

const route = useRoute()
const router = useRouter()

const courses = ref([])
const loadingCourses = ref(false)
const courseId = ref(String(route.query.courseId || ''))
const starting = ref(false)
const progressVisible = ref(false)
const errorVisible = ref(false)
const errorMessage = ref(GENERATE_BUSY_MESSAGE)

async function loadCourses() {
  loadingCourses.value = true
  try {
    const { data } = await getUsersCourseList(1, 50, {})
    courses.value = data.items || data.rows || []
    if (courses.value.length) {
      const matched = courses.value.find((item) => String(item.id) === courseId.value)
      courseId.value = String((matched || courses.value[0]).id)
    }
  } catch {
    ElMessage.error('已购课程加载失败')
  } finally {
    loadingCourses.value = false
  }
}

async function start() {
  if (!courseId.value) {
    ElMessage.warning('请先选择课程')
    return
  }
  if (starting.value) return
  starting.value = true
  progressVisible.value = true
  try {
    const res = await startChapterExam(courseId.value)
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
    // 先停表关窗并解除离开拦截再跳转，避免弹窗残留在作答页或误触发路由确认。
    progressVisible.value = false
    starting.value = false
    router.push({ name: 'ExamSession', params: { practiceId: res.data.practiceId } })
  } catch (err) {
    // 网络/后台崩溃或业务错误：关闭进度弹窗，改用可自主关闭的提示，停留在本页供重试。
    progressVisible.value = false
    errorMessage.value = resolveErrorMessage(err.message)
    errorVisible.value = true
  } finally {
    starting.value = false
  }
}

function handleBeforeUnload(event) {
  if (!starting.value) return
  event.preventDefault()
  event.returnValue = ''
}

onBeforeRouteLeave(async () => {
  if (!starting.value) return true
  try {
    await ElMessageBox.confirm(
      '正在为您生成章节考试试卷，离开后后台仍会完成出题，稍后可在「考试记录」中继续作答。确定离开当前页面吗？',
      '正在出题中',
      {
        confirmButtonText: '仍要离开',
        cancelButtonText: '继续等待',
        type: 'warning'
      }
    )
    return true
  } catch {
    return false
  }
})

onMounted(() => {
  window.addEventListener('beforeunload', handleBeforeUnload)
  loadCourses()
})

onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', handleBeforeUnload)
})
</script>

<style scoped>
.exam-page {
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
.empty { padding: 32px 20px; text-align: center; color: var(--claude-muted); font-size: 14px; }
.exam-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 20px;
}
.exam-rules { margin: 0; padding-left: 18px; color: var(--claude-muted); font-size: 13px; line-height: 1.9; }
@media (max-width: 640px) {
  .exam-page { width: calc(100% - 24px); padding: 20px 0 48px; }
  .yj-heading { align-items: flex-start; flex-direction: column; margin-bottom: 18px; }
  .panel { padding: 16px 14px; margin-bottom: 14px; }
  .course-picker { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .panel .el-button--primary { width: 100%; min-height: 42px; }
}
</style>
