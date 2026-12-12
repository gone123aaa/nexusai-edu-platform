<template>
  <section class="admin-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">题目管理 · FR-027</p>
        <h1>题目列表</h1>
        <p class="subtitle">按视频、题型、状态筛选，查看详情与上下架</p>
      </div>
    </header>

    <el-card shadow="never" class="table-card">
      <div class="toolbar">
        <el-input
          v-model="filters.videoId"
          placeholder="视频 ID"
          clearable
          class="filter-input"
          @keyup.enter="handleSearch"
        />
        <el-select v-model="filters.questionType" placeholder="题型" clearable class="filter-select">
          <el-option v-for="opt in questionTypes" :key="opt.value" :label="opt.label" :value="opt.value" />
        </el-select>
        <el-select v-model="filters.status" placeholder="状态" clearable class="filter-select">
          <el-option label="上架" value="active" />
          <el-option label="下架" value="deprecated" />
        </el-select>
        <el-button type="primary" @click="handleSearch">筛选</el-button>
        <span class="toolbar-total">共 {{ total }} 道题</span>
      </div>

      <el-table v-loading="loading" :data="items" stripe border style="width: 100%">
        <el-table-column prop="questionId" label="题目 ID" min-width="130" show-overflow-tooltip />
        <el-table-column prop="videoId" label="视频 ID" min-width="170" show-overflow-tooltip />
        <el-table-column label="题型" width="120">
          <template #default="{ row }">{{ typeLabel(row.questionType) }}</template>
        </el-table-column>
        <el-table-column prop="stem" label="题干" min-width="260" show-overflow-tooltip />
        <el-table-column label="状态" width="100" align="center">
          <template #default="{ row }">
            <el-tag :type="row.status === 'active' ? 'success' : 'info'" size="small">
              {{ row.status === 'active' ? '上架' : '下架' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ formatTime(row.createdAt) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row.questionId)">详情</el-button>
            <el-button
              link
              :type="row.status === 'active' ? 'danger' : 'success'"
              @click="toggleStatus(row)"
            >
              {{ row.status === 'active' ? '下架' : '上架' }}
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="pagination-wrap">
        <el-pagination
          background
          layout="total, prev, pager, next"
          :current-page="page"
          :page-size="pageSize"
          :total="total"
          @current-change="handlePageChange"
        />
      </div>
    </el-card>

    <el-dialog v-model="detailVisible" title="题目详情" width="640px" destroy-on-close>
      <el-descriptions v-if="detail" :column="2" border class="detail-desc">
        <el-descriptions-item label="题目 ID">{{ detail.questionId }}</el-descriptions-item>
        <el-descriptions-item label="题型">{{ typeLabel(detail.questionType) }}</el-descriptions-item>
        <el-descriptions-item label="视频 ID">{{ detail.videoId }}</el-descriptions-item>
        <el-descriptions-item label="课程 ID">{{ detail.courseId }}</el-descriptions-item>
        <el-descriptions-item label="状态">{{ detail.status }}</el-descriptions-item>
        <el-descriptions-item label="来源">{{ detail.origin }}</el-descriptions-item>
      </el-descriptions>
      <div v-if="detail" class="detail-block">
        <h4>题干</h4>
        <p>{{ detail.content?.stem }}</p>
      </div>
      <div v-if="detail?.content?.options?.length" class="detail-block">
        <h4>选项</h4>
        <p v-for="(opt, i) in detail.content.options" :key="i">{{ i }}. {{ opt }}</p>
      </div>
      <div v-if="detail?.content?.scenario" class="detail-block">
        <h4>情景</h4>
        <p>{{ detail.content.scenario }}</p>
      </div>
      <div v-if="detail" class="detail-block">
        <h4>参考答案</h4>
        <pre>{{ formatAnswer(detail.referenceAnswer) }}</pre>
      </div>
      <div v-if="detail?.explanation" class="detail-block">
        <h4>解析</h4>
        <p>{{ detail.explanation }}</p>
      </div>
    </el-dialog>
  </section>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { fetchQuestions, fetchQuestionDetail, updateQuestionStatus } from '../api'
import { QUESTION_TYPES } from '@/constants/questionTypes'
import { formatTime } from '../utils/time'

const questionTypes = QUESTION_TYPES

const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const filters = reactive({ videoId: '', questionType: '', status: '' })

const detailVisible = ref(false)
const detail = ref(null)

function typeLabel(value) {
  return questionTypes.find((t) => t.value === value)?.label || value
}

function formatAnswer(answer) {
  return Array.isArray(answer) ? answer.join(', ') : (answer ?? '')
}

async function load() {
  loading.value = true
  try {
    const params = {
      page: page.value,
      pageSize,
      videoId: filters.videoId || undefined,
      questionType: filters.questionType || undefined,
      status: filters.status || undefined
    }
    const res = await fetchQuestions(params)
    items.value = res.data?.items || []
    total.value = Number(res.data?.total) || 0
  } catch (err) {
    ElMessage.error(err?.message || '题目列表加载失败')
  } finally {
    loading.value = false
  }
}

function handleSearch() {
  page.value = 1
  load()
}

function handlePageChange(next) {
  page.value = next
  load()
}

async function openDetail(questionId) {
  try {
    const res = await fetchQuestionDetail(questionId)
    detail.value = res.data
    detailVisible.value = true
  } catch (err) {
    ElMessage.error(err?.message || '题目详情加载失败')
  }
}

async function toggleStatus(row) {
  const next = row.status === 'active' ? 'deprecated' : 'active'
  const label = next === 'active' ? '上架' : '下架'
  try {
    await ElMessageBox.confirm(`确认${label}该题目？`, '提示', { type: 'warning' })
  } catch {
    return
  }
  try {
    const res = await updateQuestionStatus(row.questionId, next)
    row.status = res.data?.status || next
    ElMessage.success(`已${label}`)
  } catch (err) {
    ElMessage.error(err?.message || '状态更新失败')
  }
}

load()
</script>

<style scoped>
.page-heading { margin-bottom: 20px; }
.eyebrow { margin: 0 0 8px; color: #2f6feb; font-size: 13px; letter-spacing: .08em; }
h1 { margin: 0; font-size: 26px; }
.subtitle { margin: 8px 0 0; color: #8a8f99; font-size: 14px; }
.table-card { border-radius: 10px; }
.toolbar { display: flex; align-items: center; gap: 10px; margin-bottom: 16px; flex-wrap: wrap; }
.filter-input { width: 200px; }
.filter-select { width: 140px; }
.toolbar-total { margin-left: auto; color: #8a8f99; font-size: 13px; }
.pagination-wrap { display: flex; justify-content: flex-end; margin-top: 18px; }
.detail-desc { margin-bottom: 16px; }
.detail-block { margin-bottom: 14px; }
.detail-block h4 { margin: 0 0 6px; font-size: 13px; color: #3c414b; }
.detail-block p, .detail-block pre { margin: 0; font-size: 13px; line-height: 1.7; color: #5a5f69; white-space: pre-wrap; }
</style>
