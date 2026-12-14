<template>
  <div>
    <site-header />
    <main class="session-page">
      <header class="yj-heading">
        <div>
          <p class="eyebrow">{{ isExam ? '章节考试' : '自主练习' }} · 作答</p>
          <h1>{{ isExam ? '章节考试' : '自主练习' }}</h1>
          <p class="subtitle">共 {{ questions.length }} 题，请完成全部作答后提交</p>
        </div>
        <div class="actions">
          <el-button :loading="submitting" type="primary" @click="submit">提交作答</el-button>
        </div>
      </header>

      <div v-if="warnings.length" class="warnings">
        <el-alert
          v-for="(warning, i) in warnings"
          :key="i"
          type="warning"
          show-icon
          :closable="false"
          :title="warning"
        />
      </div>

      <section v-for="(question, index) in questions" :key="question.questionId" class="panel question">
        <div class="q-head">
          <span class="q-index">第 {{ index + 1 }} 题</span>
          <el-tag size="small" :type="tagType(question.type)">{{ typeLabel(question.type) }}</el-tag>
        </div>
        <p class="stem">{{ question.stem }}</p>

        <pre v-if="question.code" class="code-block">{{ question.code }}</pre>
        <p v-if="question.scenario" class="scenario">{{ question.scenario }}</p>

        <!-- 不定项：多选 -->
        <el-checkbox-group v-if="question.type === 'indefinite'" v-model="answers[question.questionId]">
          <el-checkbox
            v-for="(option, oi) in question.options"
            :key="oi"
            :value="oi"
            class="option"
          >
            {{ option }}
          </el-checkbox>
        </el-checkbox-group>

        <!-- 代码填空：按空依次输入 -->
        <div v-else-if="question.type === 'code'" class="blanks">
          <div v-for="slot in blankCount(question.code)" :key="slot" class="blank-row">
            <span>空 {{ slot }}</span>
            <el-input v-model="answers[question.questionId][slot - 1]" placeholder="填写该空答案" />
          </div>
        </div>

        <!-- 论述 / 场景分析：文本作答（契约要求 answer 为 string，不是数组） -->
        <el-input
          v-else
          v-model="answers[question.questionId]"
          type="textarea"
          :rows="5"
          placeholder="请输入你的作答"
        />
      </section>

      <div class="footer-actions">
        <el-button :loading="submitting" type="primary" @click="submit">提交作答</el-button>
      </div>
    </main>

    <ProgressModal
      v-model="progressVisible"
      scene="grading"
      title="正在批改作答"
      :summary="gradingSummary"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'

import SiteHeader from '@/components/SiteHeader.vue'
import { submitPractice } from '@/api/practice'
import ProgressModal from './components/ProgressModal.vue'

const route = useRoute()
const router = useRouter()
const practiceId = String(route.params.practiceId || '')
const isExam = computed(() => route.name === 'ExamSession')

const questions = ref([])
const warnings = ref([])
const answers = ref({})
const submitting = ref(false)
const progressVisible = ref(false)
const gradingSummary = computed(() =>
  `${isExam.value ? '章节考试' : '自主练习'} · 共 ${questions.value.length} 题`
)

function typeLabel(type) {
  return { indefinite: '不定项', essay: '论述', scenario: '场景分析', code: '代码填空' }[type] || type
}
function tagType(type) {
  return { indefinite: 'primary', essay: 'success', scenario: 'warning', code: 'danger' }[type] || 'info'
}
function blankCount(code) {
  const matches = String(code || '').match(/___\(\d+\)___/g)
  return matches ? matches.length : 1
}

function initAnswers() {
  const next = {}
  for (const q of questions.value) {
    if (q.type === 'indefinite') next[q.questionId] = []
    else if (q.type === 'code') next[q.questionId] = Array(blankCount(q.code)).fill('')
    else next[q.questionId] = '' // essay/scenario：string
  }
  answers.value = next
}

onMounted(() => {
  let data = null
  try {
    data = JSON.parse(sessionStorage.getItem(`practice_active_${practiceId}`) || 'null')
  } catch {
    data = null
  }
  if (!data || !Array.isArray(data.questions)) {
    ElMessage.error('会话已失效，请重新发起练习')
    router.replace(isExam.value ? '/exam' : '/practice')
    return
  }
  questions.value = data.questions
  warnings.value = data.warnings || []
  initAnswers()
})

async function submit() {
  const unanswered = questions.value.find((q) => {
    const value = answers.value[q.questionId]
    if (typeof value === 'string') return value.trim() === ''
    return !value || value.length === 0 || value.every((v) => v === '' || v === undefined)
  })
  if (unanswered && !(await ElMessageBox.confirm('仍有题目未作答，确定提交吗？', '提示', {
    confirmButtonText: '确定提交',
    cancelButtonText: '继续作答',
    type: 'warning'
  }).catch(() => false))) {
    return
  }

  submitting.value = true
  progressVisible.value = true
  try {
    const payload = questions.value.map((q) => ({ questionId: q.questionId, answer: answers.value[q.questionId] }))
    await submitPractice(practiceId, payload)
    sessionStorage.removeItem(`practice_active_${practiceId}`)
    // 先停表关窗再跳转，避免弹窗残留在结果页。
    progressVisible.value = false
    router.push({ name: isExam.value ? 'ExamResult' : 'PracticeResult', params: { practiceId } })
  } catch (err) {
    // 批改失败保留作答与页面状态，弹窗关闭后用页面级提示反馈准确原因。
    progressVisible.value = false
    ElMessage.error(err.message || '提交失败，请重试')
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.session-page {
  background: var(--claude-bg);
  max-width: 900px;
  min-height: calc(100vh - 61px);
  margin: 0 auto;
  padding: 40px 32px 64px;
  color: var(--claude-ink);
}
.yj-heading {
  display: flex; align-items: flex-end; justify-content: space-between; gap: 16px;
  margin-bottom: 20px; padding: 28px 30px;
  border: 1px solid var(--claude-border); border-radius: 8px; background: var(--claude-surface);
}
.eyebrow { margin: 0 0 10px; color: var(--claude-accent); font-size: 13px; font-weight: 600; letter-spacing: .08em; }
h1 { margin: 0; font-size: clamp(26px, 4vw, 36px); }
.subtitle { color: var(--claude-muted); line-height: 1.6; font-size: 14px; }
.actions .el-button { margin: 0; }
.warnings { display: grid; gap: 8px; margin-bottom: 16px; }
.panel { margin-bottom: 16px; padding: 22px 24px; background: var(--claude-card); border: 1px solid var(--claude-border); border-radius: 8px; }
.q-head { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; }
.q-index { color: var(--claude-accent); font-weight: 600; font-size: 14px; }
.stem { margin: 0 0 16px; font-size: 15px; line-height: 1.7; }
.code-block, .scenario {
  margin: 0 0 16px; padding: 14px 16px; border-radius: 6px;
  background: var(--claude-surface); border: 1px solid var(--claude-border);
  font-size: 13px; line-height: 1.6; white-space: pre-wrap; overflow-x: auto;
}
.option { display: block; margin: 0 0 10px; }
.blanks { display: grid; gap: 12px; }
.blank-row { display: flex; align-items: center; gap: 12px; }
.blank-row span { width: 40px; color: var(--claude-muted); font-size: 13px; }
.footer-actions { display: flex; justify-content: flex-end; }
@media (max-width: 640px) {
  .session-page { padding: 24px 16px 48px; }
  .yj-heading { align-items: flex-start; flex-direction: column; padding: 22px 20px; }
}
</style>
