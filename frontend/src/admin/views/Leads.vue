<template>
  <section class="admin-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">线索管理 · FR-028</p>
        <h1>线索列表</h1>
        <p class="subtitle">查看学员完整联系方式，可更新跟进状态与备注</p>
      </div>
    </header>

    <el-card shadow="never" class="table-card">
      <div class="toolbar">
        <el-input
          v-model="filters.direction"
          placeholder="意向方向"
          clearable
          class="filter-input"
          @keyup.enter="handleSearch"
        />
        <el-select v-model="filters.vipReported" placeholder="VIP 上报" clearable class="filter-select">
          <el-option label="已上报" value="true" />
          <el-option label="未上报" value="false" />
        </el-select>
        <el-select v-model="filters.followStatus" placeholder="跟进状态" clearable class="filter-select">
          <el-option v-for="opt in followStatuses" :key="opt.value" :label="opt.label" :value="opt.value" />
        </el-select>
        <el-button type="primary" @click="handleSearch">筛选</el-button>
        <span class="toolbar-total">共 {{ total }} 条线索</span>
      </div>

      <el-table v-loading="loading" :data="items" stripe border style="width: 100%">
        <el-table-column prop="leadId" label="线索 ID" min-width="120" show-overflow-tooltip />
        <el-table-column label="联系方式" min-width="150">
          <template #default="{ row }">
            <span>{{ contactLabel(row.contactType) }} · {{ row.contactValue }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="intentDirection" label="意向方向" min-width="180" show-overflow-tooltip />
        <el-table-column label="VIP 上报" width="100" align="center">
          <template #default="{ row }">
            <el-tag :type="row.vipReported ? 'warning' : 'info'" size="small">
              {{ row.vipReported ? '已上报' : '未上报' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="跟进状态" width="110" align="center">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.followStatus)" size="small">
              {{ statusLabel(row.followStatus) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="remark" label="备注" min-width="180" show-overflow-tooltip />
        <el-table-column label="创建时间" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ formatTime(row.createdAt) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="100" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openFollow(row)">跟进</el-button>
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

    <el-dialog v-model="followVisible" title="更新跟进状态" width="480px" destroy-on-close>
      <el-form :model="followForm" label-position="top">
        <el-form-item label="跟进状态">
          <el-select v-model="followForm.followStatus" class="full-width">
            <el-option v-for="opt in followStatuses" :key="opt.value" :label="opt.label" :value="opt.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="跟进备注">
          <el-input v-model="followForm.followNote" type="textarea" :rows="3" placeholder="记录本次跟进情况" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="followVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitFollow">保存</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { fetchLeads, updateLeadFollow } from '../api'
import { formatTime } from '../utils/time'

const followStatuses = [
  { value: 'new', label: '待跟进' },
  { value: 'contacted', label: '已联系' },
  { value: 'converted', label: '已转化' },
  { value: 'invalid', label: '无效' }
]

const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const filters = reactive({ direction: '', vipReported: '', followStatus: '' })

const followVisible = ref(false)
const saving = ref(false)
const currentLead = ref(null)
const followForm = reactive({ followStatus: 'new', followNote: '' })

function contactLabel(type) {
  return { phone: '手机', wechat: '微信', email: '邮箱' }[type] || type || '未知'
}

function statusLabel(status) {
  return followStatuses.find((s) => s.value === status)?.label || status
}

function statusTagType(status) {
  return { new: 'info', contacted: 'primary', converted: 'success', invalid: 'danger' }[status] || 'info'
}

async function load() {
  loading.value = true
  try {
    const params = {
      page: page.value,
      pageSize,
      direction: filters.direction || undefined,
      vipReported: filters.vipReported === '' ? undefined : filters.vipReported === 'true',
      followStatus: filters.followStatus || undefined
    }
    const res = await fetchLeads(params)
    items.value = res.data?.items || []
    total.value = Number(res.data?.total) || 0
  } catch (err) {
    ElMessage.error(err?.message || '线索列表加载失败')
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

function openFollow(row) {
  currentLead.value = row
  followForm.followStatus = row.followStatus || 'new'
  followForm.followNote = row.followNote || ''
  followVisible.value = true
}

async function submitFollow() {
  if (!currentLead.value) return
  saving.value = true
  try {
    const res = await updateLeadFollow(
      currentLead.value.leadId,
      followForm.followStatus,
      followForm.followNote
    )
    const idx = items.value.findIndex((item) => item.leadId === currentLead.value.leadId)
    if (idx >= 0 && res.data) {
      items.value[idx] = { ...items.value[idx], ...res.data }
    }
    followVisible.value = false
    ElMessage.success('跟进状态已更新')
  } catch (err) {
    ElMessage.error(err?.message || '更新失败')
  } finally {
    saving.value = false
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
.filter-input { width: 180px; }
.filter-select { width: 140px; }
.toolbar-total { margin-left: auto; color: #8a8f99; font-size: 13px; }
.pagination-wrap { display: flex; justify-content: flex-end; margin-top: 18px; }
.full-width { width: 100%; }
</style>
