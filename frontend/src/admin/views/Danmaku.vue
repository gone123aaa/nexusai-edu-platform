<template>
  <section class="danmaku-admin">
    <div class="toolbar">
      <el-input
        v-model="filters.keyword"
        placeholder="按弹幕内容搜索"
        clearable
        class="filter-input"
        @keyup.enter="handleSearch"
      />
      <el-input
        v-model="filters.videoId"
        placeholder="视频 ID"
        clearable
        class="filter-id"
        @keyup.enter="handleSearch"
      />
      <el-input
        v-model="filters.courseId"
        placeholder="课程 ID"
        clearable
        class="filter-id"
        @keyup.enter="handleSearch"
      />
      <el-button type="primary" @click="handleSearch">查询</el-button>
      <el-button @click="handleReset">重置</el-button>
    </div>

    <el-table v-loading="loading" :data="items" border stripe class="danmaku-table">
      <el-table-column prop="content" label="弹幕内容" min-width="240" show-overflow-tooltip />
      <el-table-column label="样式" width="120">
        <template #default="{ row }">
          <span class="style-cell">
            <span class="color-chip" :style="{ backgroundColor: row.color || '#FFFFFF' }" />
            <el-tag size="small" effect="plain">{{ modeLabel(row.mode) }}</el-tag>
          </span>
        </template>
      </el-table-column>
      <el-table-column label="时间点" width="90">
        <template #default="{ row }">{{ formatSeconds(row.timeSeconds) }}</template>
      </el-table-column>
      <el-table-column prop="senderNickname" label="发送人" width="120" show-overflow-tooltip />
      <el-table-column prop="videoId" label="视频 ID" width="170" show-overflow-tooltip />
      <el-table-column prop="courseId" label="课程 ID" width="170" show-overflow-tooltip />
      <el-table-column label="发送时间" width="170">
        <template #default="{ row }">{{ formatTime(row.createdAt) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="96" fixed="right">
        <template #default="{ row }">
          <el-button
            type="danger"
            link
            :loading="deletingId === row.id"
            @click="handleDelete(row)"
          >
            删除
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <div v-if="total > 0" class="pager">
      <el-pagination
        background
        layout="total, prev, pager, next"
        :current-page="page"
        :page-size="pageSize"
        :total="total"
        @current-change="handlePageChange"
      />
    </div>
  </section>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { deleteDanmaku, fetchDanmakuList } from '../api'

const loading = ref(false)
const deletingId = ref('')
const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20

const filters = reactive({
  keyword: '',
  videoId: '',
  courseId: ''
})

function modeLabel(mode) {
  return ({ scroll: '滚动', top: '顶部', bottom: '底部' })[mode] || mode || '滚动'
}

function formatSeconds(sec) {
  const s = Math.max(0, Math.round(Number(sec) || 0))
  const m = Math.floor(s / 60)
  const rem = s % 60
  return `${String(m).padStart(2, '0')}:${String(rem).padStart(2, '0')}`
}

function formatTime(iso) {
  if (!iso) return '-'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleString('zh-CN', { hour12: false })
}

async function loadList() {
  loading.value = true
  try {
    const res = await fetchDanmakuList({
      keyword: filters.keyword.trim() || undefined,
      videoId: filters.videoId.trim() || undefined,
      courseId: filters.courseId.trim() || undefined,
      page: page.value,
      pageSize
    })
    items.value = res?.data?.items || []
    total.value = Number(res?.data?.total) || 0
  } catch (err) {
    ElMessage.error(err?.message || '弹幕列表加载失败')
  } finally {
    loading.value = false
  }
}

function handleSearch() {
  page.value = 1
  loadList()
}

function handleReset() {
  filters.keyword = ''
  filters.videoId = ''
  filters.courseId = ''
  page.value = 1
  loadList()
}

function handlePageChange(nextPage) {
  page.value = nextPage
  loadList()
}

async function handleDelete(row) {
  try {
    await ElMessageBox.confirm(`确认删除弹幕「${row.content}」？删除后不可恢复。`, '删除弹幕', {
      type: 'warning',
      confirmButtonText: '确认删除',
      cancelButtonText: '取消'
    })
  } catch {
    return
  }

  deletingId.value = row.id
  try {
    await deleteDanmaku(row.id)
    ElMessage.success('弹幕已删除')
    if (items.value.length === 1 && page.value > 1) {
      page.value -= 1
    }
    await loadList()
  } catch (err) {
    ElMessage.error(err?.message || '删除弹幕失败')
  } finally {
    deletingId.value = ''
  }
}

onMounted(() => {
  loadList()
})
</script>

<style scoped>
.danmaku-admin {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.filter-input {
  width: 240px;
}
.filter-id {
  width: 180px;
}
.danmaku-table {
  width: 100%;
}
.style-cell {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.color-chip {
  display: inline-block;
  width: 16px;
  height: 16px;
  border-radius: 4px;
  border: 1px solid #d1d5db;
  flex-shrink: 0;
}
.pager {
  display: flex;
  justify-content: flex-end;
}
</style>
