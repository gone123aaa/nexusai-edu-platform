<template>
  <section class="admin-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">会话管理 · FR-029</p>
        <h1>会话列表</h1>
        <p class="subtitle">按来源与时间筛选，查看完整对话与引用来源</p>
      </div>
    </header>

    <el-card shadow="never" class="table-card">
      <div class="toolbar">
        <el-select v-model="filters.source" placeholder="来源" clearable class="filter-select">
          <el-option label="营销助手" value="sales" />
          <el-option label="答疑助手" value="teaching" />
        </el-select>
        <el-input
          v-model="filters.studentId"
          placeholder="学员 ID"
          clearable
          class="filter-input"
          @keyup.enter="handleSearch"
        />
        <el-button type="primary" @click="handleSearch">筛选</el-button>
        <span class="toolbar-total">共 {{ total }} 个会话</span>
      </div>

      <el-table v-loading="loading" :data="items" stripe border style="width: 100%">
        <el-table-column prop="conversationId" label="会话 ID" min-width="180" show-overflow-tooltip />
        <el-table-column label="来源" width="120" align="center">
          <template #default="{ row }">
            <el-tag :type="row.source === 'teaching' ? 'success' : 'warning'" size="small">
              {{ row.source === 'teaching' ? '答疑' : '营销' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="学员 / 游客" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">
            {{ row.userId || (row.source === 'sales' ? '游客' : '-') }}
          </template>
        </el-table-column>
        <el-table-column prop="messageCount" label="消息数" width="90" align="center" />
        <el-table-column label="最后消息时间" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ formatTime(row.lastMessageAt) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row.conversationId)">详情</el-button>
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

    <el-dialog v-model="detailVisible" title="会话详情" width="720px" destroy-on-close>
      <div v-if="detail" class="chat-timeline">
        <div
          v-for="msg in detail.messages || []"
          :key="msg.messageId"
          class="chat-row"
          :class="msg.role === 'user' ? 'is-user' : 'is-assistant'"
        >
          <div class="chat-meta">
            <span class="chat-role">{{ roleLabel(msg.role) }}</span>
            <time>{{ formatTime(msg.createTime) }}</time>
          </div>
          <div class="chat-bubble">{{ msg.message }}</div>
          <div v-if="msg.sources?.length" class="chat-sources">
            <div v-for="(source, i) in msg.sources" :key="i" class="source-item">
              <span class="source-title">{{ source.title }}</span>
              <span v-if="source.snippet" class="source-snippet">{{ source.snippet }}</span>
              <span v-if="typeof source.score === 'number'" class="source-score">
                相关度 {{ source.score.toFixed(2) }}
              </span>
            </div>
          </div>
        </div>
        <el-empty v-if="!detail.messages?.length" description="该会话暂无消息" />
      </div>
    </el-dialog>
  </section>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { fetchConversations, fetchConversationDetail } from '../api'

const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const filters = reactive({ source: '', studentId: '' })

const detailVisible = ref(false)
const detail = ref(null)

async function load() {
  loading.value = true
  try {
    const params = {
      page: page.value,
      pageSize,
      source: filters.source || undefined,
      studentId: filters.studentId || undefined
    }
    const res = await fetchConversations(params)
    items.value = res.data?.items || []
    total.value = Number(res.data?.total) || 0
  } catch (err) {
    ElMessage.error(err?.message || '会话列表加载失败')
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

async function openDetail(conversationId) {
  try {
    const res = await fetchConversationDetail(conversationId)
    detail.value = res.data
    detailVisible.value = true
  } catch (err) {
    ElMessage.error(err?.message || '会话详情加载失败')
  }
}

function roleLabel(role) {
  if (role === 'user') {
    return detail.value?.source === 'sales' ? '游客' : '学员'
  }
  return '助手'
}

function formatTime(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', { hour12: false })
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
.filter-input { width: 180px; }
.filter-select { width: 140px; }
.toolbar-total { margin-left: auto; color: #8a8f99; font-size: 13px; }
.pagination-wrap { display: flex; justify-content: flex-end; margin-top: 18px; }
.chat-timeline { display: flex; flex-direction: column; gap: 16px; max-height: 60vh; overflow-y: auto; padding-right: 4px; }
.chat-row.is-assistant { align-self: flex-end; max-width: 82%; }
.chat-row.is-user { align-self: flex-start; max-width: 82%; }
.chat-meta { display: flex; align-items: center; gap: 10px; margin-bottom: 5px; color: #9aa0aa; font-size: 11px; }
.chat-role { font-weight: 600; color: #5a5f69; }
.chat-bubble { padding: 10px 14px; border-radius: 10px; background: #f0f4ff; line-height: 1.7; font-size: 13px; white-space: pre-wrap; }
.chat-row.is-user .chat-bubble { background: #f4f5f7; }
.chat-sources { margin-top: 8px; display: flex; flex-direction: column; gap: 6px; }
.source-item { display: flex; flex-direction: column; gap: 2px; padding: 8px 10px; border-left: 2px solid #2f6feb; background: #f7f9fc; border-radius: 0 6px 6px 0; }
.source-title { font-size: 12px; color: #2f6feb; font-weight: 600; }
.source-snippet { font-size: 12px; color: #5a5f69; line-height: 1.5; }
.source-score { font-size: 11px; color: #9aa0aa; }
</style>
