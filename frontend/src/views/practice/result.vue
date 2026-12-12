<template>
  <div>
    <site-header />
    <main class="result-page">
      <header class="yj-heading">
        <div>
          <p class="eyebrow">{{ isExam ? '章节考试' : '自主练习' }} · 结果</p>
          <h1>{{ isExam ? '考试结果' : '练习结果' }}</h1>
          <p class="subtitle">{{ detail.courseTitle || '' }} · 提交于 {{ formatTime(detail.submittedAt) }}</p>
        </div>
        <div class="actions">
          <el-button @click="router.push(isExam ? '/exam' : '/practice')">再来一次</el-button>
          <el-button @click="router.push('/practice/history')">练习记录</el-button>
        </div>
      </header>

      <section v-loading="loading" class="panel score-panel">
        <div class="score-grid">
          <div class="score-item"><span>得分</span><strong>{{ detail.totalScore }}</strong></div>
          <div class="score-item"><span>满分</span><strong>{{ detail.fullScore }}</strong></div>
          <div class="score-item">
            <span>正确率</span>
            <strong>{{ accuracy }}</strong>
          </div>
          <div class="score-item">
            <span>待人工复核</span>
            <strong>{{ detail.pendingReviewCount }}</strong>
          </div>
        </div>
        <el-alert
          v-if="detail.pendingReviewCount"
          type="info"
          show-icon
          :closable="false"
          title="部分主观题由 AI 批改，结果待人工复核，不计入得分。"
        />
      </section>

      <section v-for="(item, index) in detail.results" :key="item.questionId" class="panel question">
        <div class="q-head">
          <span class="q-index">第 {{ index + 1 }} 题</span>
          <el-tag size="small" :type="tagType(item.type)">{{ typeLabel(item.type) }}</el-tag>
          <el-tag v-if="item.status === 'pending_review'" size="small" type="info" effect="plain">待人工复核</el-tag>
          <el-tag v-else size="small" :type="item.isCorrect ? 'success' : 'danger'" effect="plain">
            {{ item.isCorrect ? '正确' : '错误' }} · {{ item.score }}/{{ item.fullScore }}
          </el-tag>
        </div>
        <p class="stem">{{ item.stem }}</p>
        <p v-if="item.scenario" class="scenario">{{ item.scenario }}</p>
        <ul v-if="item.options && item.options.length" class="options">
          <li
            v-for="(option, oi) in item.options"
            :key="oi"
            :class="{ 'is-answer': isChoiceAnswer(item.answer, oi, item.referenceAnswer) }"
          >
            <span class="option-index">{{ optionLabel(oi) }}</span>{{ option }}
          </li>
        </ul>
        <pre v-if="item.code" class="code-block">{{ item.code }}</pre>
        <p class="line"><span class="label">你的作答：</span>{{ displayAnswer(item) }}</p>
        <p class="line"><span class="label">参考答案：</span>{{ displayReference(item) }}</p>
        <p class="line"><span class="label">点评：</span>{{ item.feedback }}</p>
        <p v-if="item.explanation" class="line"><span class="label">解析：</span>{{ item.explanation }}</p>
      </section>
    </main>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import SiteHeader from '@/components/SiteHeader.vue'
import { getPracticeDetail } from '@/api/practice'

const route = useRoute()
const router = useRouter()
const practiceId = String(route.params.practiceId || '')
const isExam = computed(() => route.name === 'ExamResult')

const detail = ref({ results: [], totalScore: 0, fullScore: 0, pendingReviewCount: 0 })
const loading = ref(true)

const accuracy = computed(() => {
  const full = Number(detail.value.fullScore || 0)
  return full > 0 ? `${Number((Number(detail.value.totalScore) / full * 100).toFixed(1))}%` : '-'
})

function typeLabel(type) {
  return { indefinite: '不定项', essay: '论述', scenario: '场景分析', code: '代码填空' }[type] || type
}
function tagType(type) {
  return { indefinite: 'primary', essay: 'success', scenario: 'warning', code: 'danger' }[type] || 'info'
}
function optionLabel(index) {
  return String.fromCharCode(65 + Number(index)) // 0 -> A
}
function formatAnswer(value) {
  if (Array.isArray(value)) return value.length ? value.join(' / ') : '（未作答）'
  return value || '（未作答）'
}
// 选择题把下标换成选项文本，避免只显示 0 / 2。
function choiceText(options, value) {
  if (!Array.isArray(options) || !options.length) return ''
  const indexes = Array.isArray(value) ? value : [value]
  return indexes
    .map((i) => (Number.isInteger(i) && i >= 0 && i < options.length ? `${optionLabel(i)}. ${options[i]}` : String(i)))
    .join('；')
}
function displayAnswer(item) {
  if (item.type === 'indefinite') return choiceText(item.options, item.answer) || '（未作答）'
  return formatAnswer(item.answer)
}
function displayReference(item) {
  if (item.type === 'indefinite') return choiceText(item.options, item.referenceAnswer) || '-'
  return formatAnswer(item.referenceAnswer)
}
function isChoiceAnswer(answer, optionIndex, reference) {
  return Array.isArray(reference)
    ? reference.includes(optionIndex)
    : answer === optionIndex
}
function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { hour12: false })
}

onMounted(async () => {
  try {
    const res = await getPracticeDetail(practiceId)
    detail.value = res.data || detail.value
  } catch (err) {
    ElMessage.error(err.message || '结果加载失败')
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.result-page {
  background: var(--claude-bg); max-width: 900px; min-height: calc(100vh - 61px);
  margin: 0 auto; padding: 40px 32px 64px; color: var(--claude-ink);
}
.yj-heading {
  display: flex; align-items: flex-end; justify-content: space-between; gap: 16px;
  margin-bottom: 20px; padding: 28px 30px;
  border: 1px solid var(--claude-border); border-radius: 8px; background: var(--claude-surface);
}
.eyebrow { margin: 0 0 10px; color: var(--claude-accent); font-size: 13px; font-weight: 600; letter-spacing: .08em; }
h1 { margin: 0; font-size: clamp(26px, 4vw, 36px); }
.subtitle { color: var(--claude-muted); line-height: 1.6; font-size: 14px; }
.actions { display: flex; gap: 10px; }
.actions .el-button { margin: 0; }
.panel { margin-bottom: 16px; padding: 22px 24px; background: var(--claude-card); border: 1px solid var(--claude-border); border-radius: 8px; }
.score-panel { display: grid; gap: 16px; }
.score-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; }
.score-item { display: grid; gap: 6px; padding: 14px 16px; background: var(--claude-surface); border: 1px solid var(--claude-border); border-radius: 6px; }
.score-item span { color: var(--claude-muted); font-size: 13px; }
.score-item strong { font-size: 24px; font-variant-numeric: tabular-nums; }
.q-head { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-bottom: 12px; }
.q-index { color: var(--claude-accent); font-weight: 600; font-size: 14px; }
.stem { margin: 0 0 14px; font-size: 15px; line-height: 1.7; }
.scenario { margin: 0 0 12px; padding: 12px 14px; border-radius: 6px; background: var(--claude-surface); border: 1px solid var(--claude-border); color: var(--claude-muted); font-size: 13px; line-height: 1.7; }
.options { list-style: none; margin: 0 0 14px; padding: 0; display: grid; gap: 6px; }
.options li { padding: 8px 12px; border-radius: 6px; border: 1px solid var(--claude-border); font-size: 14px; line-height: 1.6; }
.options li.is-answer {
  border-color: #22c55e;
  background: #c8f7d4;
}
.options li.is-answer .option-index {
  color: #15803d;
}
.option-index { display: inline-block; width: 24px; color: var(--claude-accent); font-weight: 600; }
.code-block { margin: 0 0 14px; padding: 14px 16px; border-radius: 6px; background: var(--claude-surface); border: 1px solid var(--claude-border); font-size: 13px; white-space: pre-wrap; overflow-x: auto; }
.line { margin: 6px 0; font-size: 14px; line-height: 1.7; }
.label { color: var(--claude-muted); }
@media (max-width: 640px) {
  .result-page { padding: 24px 16px 48px; }
  .yj-heading { align-items: flex-start; flex-direction: column; padding: 22px 20px; }
  .score-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
