<template>
  <section class="admin-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">学情与练习看板 · FR-033</p>
        <h1>学情看板</h1>
        <p class="subtitle">多学员学情对比，下钻查看练习记录与逐题作答明细（只读）</p>
      </div>
      <el-button :loading="loading" @click="loadStudents">刷新</el-button>
    </header>

    <el-card shadow="never" class="table-card">
      <div class="toolbar">
        <span class="toolbar-total">共 {{ students.length }} 名有已提交练习的学员</span>
      </div>
      <el-table v-loading="loading" :data="students" stripe border style="width: 100%">
        <el-table-column prop="studentId" label="学员 ID" min-width="180" show-overflow-tooltip />
        <el-table-column prop="submittedCount" label="已提交会话" width="120" align="center" />
        <el-table-column prop="answerCount" label="作答数" width="100" align="center" />
        <el-table-column label="整体正确率" width="120" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.overallAccuracy !== null" :type="accuracyType(row.overallAccuracy)" size="small">
              {{ formatPercent(row.overallAccuracy) }}
            </el-tag>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="平均得分率" width="120" align="center">
          <template #default="{ row }">
            {{ row.averageScore !== null ? formatPercent(row.averageScore) : '—' }}
          </template>
        </el-table-column>
        <el-table-column label="最近活跃" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ formatTime(row.lastActiveAt) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openStudent(row.studentId)">详情</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!loading && students.length === 0" description="暂无学情数据" />
    </el-card>

    <el-dialog v-model="studentVisible" :title="`学员学情 · ${activeStudent}`" width="900px" destroy-on-close>
      <div v-if="student" class="summary-strip">
        <div class="summary-item"><span>已提交会话</span><strong>{{ student.submittedCount }}</strong></div>
        <div class="summary-item"><span>作答数</span><strong>{{ student.answerCount }}</strong></div>
        <div class="summary-item"><span>整体正确率</span><strong>{{ student.overallAccuracy !== null ? formatPercent(student.overallAccuracy) : '—' }}</strong></div>
        <div class="summary-item"><span>平均得分率</span><strong>{{ student.averageScore !== null ? formatPercent(student.averageScore) : '—' }}</strong></div>
      </div>

      <h3 class="section-title">练习记录</h3>
      <div class="toolbar">
        <el-select v-model="sessionFilter" placeholder="会话类型" clearable class="filter-select">
          <el-option label="自主练习" value="practice" />
          <el-option label="章节考试" value="chapter_exam" />
        </el-select>
        <el-button @click="loadSessions">筛选</el-button>
      </div>
      <el-table v-loading="sessionLoading" :data="sessions" stripe border style="width: 100%" size="small">
        <el-table-column prop="courseTitle" label="课程" min-width="150" show-overflow-tooltip />
        <el-table-column label="类型" width="110" align="center">
          <template #default="{ row }">
            <el-tag :type="row.sessionType === 'chapter_exam' ? 'warning' : 'primary'" size="small">
              {{ row.sessionType === 'chapter_exam' ? '章节考试' : '自主练习' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100" align="center">
          <template #default="{ row }">
            <el-tag :type="row.status === 'submitted' ? 'success' : 'info'" size="small">
              {{ row.status === 'submitted' ? '已提交' : '进行中' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="得分" width="100" align="center">
          <template #default="{ row }">
            {{ row.totalScore !== null ? `${row.totalScore}/${row.fullScore ?? '—'}` : '—' }}
          </template>
        </el-table-column>
        <el-table-column prop="questionCount" label="题数" width="70" align="center" />
        <el-table-column label="开始时间" min-width="170" show-overflow-tooltip>
          <template #default="{ row }">{{ formatTime(row.createdAt) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="80" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openAnswers(row.practiceId)">作答</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div class="pagination-wrap">
        <el-pagination
          background
          layout="total, prev, pager, next"
          :current-page="sessionPage"
          :page-size="sessionPageSize"
          :total="sessionTotal"
          @current-change="handleSessionPage"
        />
      </div>
    </el-dialog>

    <el-dialog v-model="answersVisible" title="逐题作答明细" width="820px" destroy-on-close>
      <el-table v-loading="answerLoading" :data="answers" stripe border style="width: 100%" size="small">
        <el-table-column prop="stem" label="题干" min-width="220" show-overflow-tooltip />
        <el-table-column prop="questionType" label="题型" width="120" />
        <el-table-column label="判定" width="90" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.isCorrect === true" type="success" size="small">正确</el-tag>
            <el-tag v-else-if="row.isCorrect === false" type="danger" size="small">错误</el-tag>
            <el-tag v-else type="info" size="small">待评</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="得分" width="100" align="center">
          <template #default="{ row }">
            {{ row.score !== null ? `${row.score}/${row.fullScore}` : '—' }}
          </template>
        </el-table-column>
        <el-table-column label="作答时间" min-width="170" show-overflow-tooltip>
          <template #default="{ row }">{{ formatTime(row.answeredAt) }}</template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!answerLoading && answers.length === 0" description="暂无作答记录" />
    </el-dialog>
  </section>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  fetchAnalyticsStudents,
  fetchAnalyticsStudent,
  fetchPracticeSessions,
  fetchPracticeAnswers
} from '../api'
import { formatTime } from '../utils/time'

const loading = ref(false)
const students = ref([])

const studentVisible = ref(false)
const activeStudent = ref('')
const student = ref(null)
const sessionLoading = ref(false)
const sessions = ref([])
const sessionFilter = ref('')
const sessionPage = ref(1)
const sessionPageSize = ref(10)
const sessionTotal = ref(0)

const answersVisible = ref(false)
const answerLoading = ref(false)
const answers = ref([])

function formatPercent(value) {
  return `${(Number(value) * 100).toFixed(1)}%`
}
function accuracyType(value) {
  if (value >= 0.8) return 'success'
  if (value >= 0.6) return 'warning'
  return 'danger'
}

async function loadStudents() {
  loading.value = true
  try {
    const res = await fetchAnalyticsStudents()
    students.value = res.data?.items || []
  } catch (err) {
    ElMessage.error(err?.message || '学情数据加载失败')
  } finally {
    loading.value = false
  }
}

async function openStudent(studentId) {
  activeStudent.value = studentId
  studentVisible.value = true
  sessionFilter.value = ''
  sessionPage.value = 1
  try {
    const res = await fetchAnalyticsStudent(studentId)
    student.value = res.data || null
  } catch {
    student.value = null
  }
  await loadSessions()
}

async function loadSessions() {
  sessionLoading.value = true
  try {
    const params = { page: sessionPage.value, pageSize: sessionPageSize.value }
    if (activeStudent.value) params.studentId = activeStudent.value
    if (sessionFilter.value) params.sessionType = sessionFilter.value
    const res = await fetchPracticeSessions(params)
    sessions.value = res.data?.items || []
    sessionTotal.value = res.data?.total || 0
  } catch (err) {
    ElMessage.error(err?.message || '练习记录加载失败')
  } finally {
    sessionLoading.value = false
  }
}

function handleSessionPage(page) {
  sessionPage.value = page
  loadSessions()
}

async function openAnswers(practiceId) {
  answersVisible.value = true
  answerLoading.value = true
  try {
    const res = await fetchPracticeAnswers(practiceId)
    answers.value = res.data?.items || []
  } catch (err) {
    ElMessage.error(err?.message || '作答明细加载失败')
    answers.value = []
  } finally {
    answerLoading.value = false
  }
}

loadStudents()
</script>

<style scoped>
.admin-page { max-width: 1200px; }
.page-heading { display: flex; align-items: flex-start; justify-content: space-between; margin-bottom: 18px; }
.eyebrow { margin: 0 0 6px; color: #909399; font-size: 12px; letter-spacing: .08em; }
h1 { margin: 0 0 6px; font-size: 24px; }
.subtitle { margin: 0; color: #606266; font-size: 13px; }
.table-card { border-radius: 10px; }
.toolbar { display: flex; align-items: center; gap: 10px; margin-bottom: 14px; }
.filter-select { width: 160px; }
.toolbar-total { color: #606266; font-size: 13px; }
.muted { color: #c0c4cc; }
.summary-strip { display: flex; gap: 12px; margin-bottom: 18px; }
.summary-item { flex: 1; padding: 12px 16px; background: #f5f7fa; border-radius: 8px; }
.summary-item span { display: block; color: #909399; font-size: 12px; margin-bottom: 6px; }
.summary-item strong { font-size: 18px; }
.section-title { margin: 6px 0 12px; font-size: 15px; }
.pagination-wrap { display: flex; justify-content: flex-end; margin-top: 14px; }
</style>
