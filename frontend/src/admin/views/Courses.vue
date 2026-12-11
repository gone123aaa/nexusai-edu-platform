<template>
  <section class="admin-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">课程管理 · FR-026</p>
        <h1>课程列表</h1>
        <p class="subtitle">只读展示外部课程系统同步的课程，不支持编辑（D-14）</p>
      </div>
    </header>

    <el-card shadow="never" class="table-card">
      <div class="toolbar">
        <el-input
          v-model="keyword"
          placeholder="搜索课程标题"
          clearable
          class="search-input"
          @keyup.enter="handleSearch"
          @clear="handleSearch"
        />
        <el-button type="primary" @click="handleSearch">搜索</el-button>
        <span class="toolbar-total">共 {{ total }} 门课程</span>
      </div>

      <el-table v-loading="loading" :data="items" stripe border style="width: 100%">
        <el-table-column prop="courseId" label="课程 ID" min-width="180" show-overflow-tooltip />
        <el-table-column prop="title" label="课程标题" min-width="240" show-overflow-tooltip />
        <el-table-column prop="lessonNum" label="课时数" width="90" align="center" />
        <el-table-column label="时长" width="110" align="center">
          <template #default="{ row }">{{ formatDuration(row.durationSeconds) }}</template>
        </el-table-column>
        <el-table-column label="价格" width="100" align="right">
          <template #default="{ row }">¥{{ row.price }}</template>
        </el-table-column>
        <el-table-column label="封面" width="90" align="center">
          <template #default="{ row }">
            <el-image
              :src="resolveCourseCover(row)"
              :preview-src-list="[resolveCourseCover(row)]"
              preview-teleported
              fit="cover"
              class="cover-thumb"
            >
              <template #error><span class="cover-fallback">图</span></template>
            </el-image>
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
  </section>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { fetchCourses } from '../api'
import { resolveCourseCover } from '@/constants/subjects'

const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 10
const keyword = ref('')
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    const res = await fetchCourses({ page: page.value, pageSize, keyword: keyword.value || undefined })
    items.value = res.data?.items || []
    total.value = Number(res.data?.total) || 0
  } catch (err) {
    ElMessage.error(err?.message || '课程列表加载失败')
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

function formatDuration(seconds) {
  const totalSeconds = Number(seconds) || 0
  const minutes = Math.round(totalSeconds / 60)
  return `${minutes} 分钟`
}

load()
</script>

<style scoped>
.page-heading { margin-bottom: 20px; }
.eyebrow { margin: 0 0 8px; color: #2f6feb; font-size: 13px; letter-spacing: .08em; }
h1 { margin: 0; font-size: 26px; }
.subtitle { margin: 8px 0 0; color: #8a8f99; font-size: 14px; }
.table-card { border-radius: 10px; }
.toolbar { display: flex; align-items: center; gap: 10px; margin-bottom: 16px; }
.search-input { width: 260px; }
.toolbar-total { margin-left: auto; color: #8a8f99; font-size: 13px; }
.pagination-wrap { display: flex; justify-content: flex-end; margin-top: 18px; }
.cover-thumb { width: 48px; height: 32px; border-radius: 4px; }
.cover-fallback { display: inline-grid; place-items: center; width: 48px; height: 32px; background: #f0f2f5; color: #a0a4ad; font-size: 12px; border-radius: 4px; }
</style>
