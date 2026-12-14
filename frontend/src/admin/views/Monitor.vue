<template>
  <section class="admin-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">系统监控 · FR-035</p>
        <h1>系统监控</h1>
        <p class="subtitle">健康检查、token 用量与后台任务状态；异常仅展示，不自动告警</p>
      </div>
      <el-button size="small" @click="loadAll">刷新</el-button>
    </header>

    <el-card shadow="never" class="table-card">
      <template #header><span class="card-header">健康状态</span></template>
      <div class="health-grid">
        <div v-for="item in health" :key="item.name" class="health-item" :class="`health-${item.status}`">
          <span class="health-dot" />
          <div class="health-info">
            <div class="health-name">{{ item.name }}</div>
            <div class="health-detail">{{ item.detail }}</div>
          </div>
          <el-tag :type="healthTag(item.status)" size="small">{{ healthLabel(item.status) }}</el-tag>
        </div>
      </div>
      <el-alert
        v-if="health.length && !healthy"
        title="存在异常项，请检查依赖服务或数据文件"
        type="warning"
        :closable="false"
        show-icon
        class="health-alert"
      />
    </el-card>

    <el-card shadow="never" class="table-card">
      <template #header>
        <div class="card-header">
          <span>Token 用量</span>
          <el-select v-model="days" size="small" class="days-select" @change="loadTokenUsage">
            <el-option :value="7" label="近 7 天" />
            <el-option :value="30" label="近 30 天" />
          </el-select>
        </div>
      </template>
      <el-alert
        v-if="!tokenConnected"
        :title="tokenMessage"
        type="info"
        :closable="false"
        show-icon
      />
      <el-table v-else :data="tokenItems" stripe border style="width: 100%">
        <el-table-column prop="date" label="日期" min-width="140" />
        <el-table-column prop="model" label="模型" min-width="160" show-overflow-tooltip />
        <el-table-column prop="promptTokens" label="Prompt tokens" min-width="140" />
        <el-table-column prop="completionTokens" label="Completion tokens" min-width="160" />
        <el-table-column prop="callCount" label="调用次数" width="110" align="center" />
      </el-table>
      <el-empty v-if="tokenConnected && tokenItems.length === 0" description="暂无用量数据" />
    </el-card>

    <el-card shadow="never" class="table-card">
      <template #header>
        <div class="card-header">
          <span>后台任务</span>
          <el-select v-model="taskType" size="small" clearable placeholder="全部类型" class="type-select" @change="loadTasks">
            <el-option value="config_change" label="配置变更" />
            <el-option value="document_import" label="文档导入" />
          </el-select>
        </div>
      </template>
      <el-table :data="tasks" stripe border style="width: 100%" max-height="420">
        <el-table-column prop="taskId" label="任务 ID" min-width="180" show-overflow-tooltip />
        <el-table-column prop="taskType" label="类型" width="150" />
        <el-table-column label="状态" width="120" align="center">
          <template #default="{ row }">
            <el-tag :type="statusTag(row.status)" size="small">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="filename" label="文件" min-width="160" show-overflow-tooltip />
        <el-table-column label="开始时间" min-width="190">
          <template #default="{ row }">{{ formatTime(row.startedAt) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openLogs(row)">日志</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="tasks.length === 0" description="暂无任务记录" />
    </el-card>

    <el-dialog v-model="logsVisible" :title="`任务日志 · ${currentTaskId}`" width="640px" destroy-on-close>
      <pre class="logs-content">{{ logsText }}</pre>
      <template #footer>
        <el-button @click="logsVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  fetchMonitorHealth,
  fetchMonitorTokenUsage,
  fetchMonitorTasks,
  fetchMonitorTaskLogs
} from '../api'
import { formatTime } from '../utils/time'

const health = ref([])
const tokenItems = ref([])
const tokenConnected = ref(false)
const tokenMessage = ref('')
const days = ref(7)
const tasks = ref([])
const taskType = ref('')
const logsVisible = ref(false)
const currentTaskId = ref('')
const logsText = ref('')

const healthy = computed(() => health.value.every((i) => i.status === 'ok'))

function healthTag(status) {
  return { ok: 'success', error: 'danger', missing: 'warning' }[status] || 'info'
}
function healthLabel(status) {
  return { ok: '正常', error: '异常', missing: '缺失' }[status] || status
}
function statusTag(status) {
  const s = String(status || '')
  if (['success', 'published', 'completed'].includes(s)) return 'success'
  if (['error', 'failed', 'interrupted'].includes(s)) return 'danger'
  if (['pending', 'converting', 'indexing'].includes(s)) return 'warning'
  return 'info'
}

async function loadHealth() {
  try {
    const res = await fetchMonitorHealth()
    health.value = res.data?.items || []
  } catch (err) {
    ElMessage.error(err?.message || '健康检查失败')
  }
}
async function loadTokenUsage() {
  try {
    const res = await fetchMonitorTokenUsage({ days: days.value })
    tokenConnected.value = !!res.data?.connected
    tokenItems.value = res.data?.items || []
    tokenMessage.value = res.data?.message || '暂无用量数据'
  } catch (err) {
    ElMessage.error(err?.message || '用量加载失败')
  }
}
async function loadTasks() {
  try {
    const res = await fetchMonitorTasks({ taskType: taskType.value || undefined })
    tasks.value = res.data?.items || []
  } catch (err) {
    ElMessage.error(err?.message || '任务加载失败')
  }
}
async function openLogs(row) {
  currentTaskId.value = row.taskId
  try {
    const res = await fetchMonitorTaskLogs(row.taskId)
    const logs = res.data?.logs || []
    logsText.value = logs.length ? logs.map((l) => typeof l === 'string' ? l : JSON.stringify(l)).join('\n') : JSON.stringify(res.data?.detail || {}, null, 2)
    logsVisible.value = true
  } catch (err) {
    ElMessage.error(err?.message || '日志加载失败')
  }
}
function loadAll() {
  loadHealth()
  loadTokenUsage()
  loadTasks()
}

loadAll()
</script>

<style scoped>
.page-heading { margin-bottom: 20px; display: flex; justify-content: space-between; align-items: center; }
.eyebrow { margin: 0 0 8px; color: #2f6feb; font-size: 13px; letter-spacing: .08em; }
h1 { margin: 0; font-size: 26px; }
.subtitle { margin: 8px 0 0; color: #8a8f99; font-size: 14px; }
.table-card { border-radius: 10px; margin-bottom: 18px; }
.card-header { font-weight: 500; }
.health-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 12px; }
.health-item { display: flex; align-items: center; gap: 10px; padding: 12px 14px; border: 1px solid #ebeef5; border-radius: 8px; }
.health-dot { width: 8px; height: 8px; border-radius: 50%; background: #909399; flex-shrink: 0; }
.health-ok .health-dot { background: #67c23a; }
.health-error .health-dot { background: #f56c6c; }
.health-missing .health-dot { background: #e6a23c; }
.health-info { flex: 1; min-width: 0; }
.health-name { font-size: 13px; font-weight: 500; }
.health-detail { font-size: 12px; color: #8a8f99; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.health-alert { margin-top: 14px; }
.days-select { width: 120px; }
.type-select { width: 160px; }
.logs-content { background: #f5f7fa; padding: 14px; border-radius: 6px; font-size: 12px; line-height: 1.6; max-height: 420px; overflow: auto; white-space: pre-wrap; word-break: break-all; }
</style>
