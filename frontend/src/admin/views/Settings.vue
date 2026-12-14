<template>
  <section class="admin-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">系统配置 · FR-034</p>
        <h1>系统配置中心</h1>
        <p class="subtitle">可视化调整运行参数，仅管理员可操作。修改后立即生效，并留审计记录</p>
      </div>
      <el-button type="primary" :loading="saving" :disabled="!dirty" @click="save">保存更改</el-button>
    </header>

    <el-card v-loading="loading" shadow="never" class="table-card">
      <div v-for="group in groups" :key="group" class="config-group">
        <h3 class="group-title">{{ group }}</h3>
        <el-table :data="grouped[group]" stripe border style="width: 100%">
          <el-table-column label="参数" min-width="230">
            <template #default="{ row }">
              <div class="key-cell">{{ row.key }}</div>
              <div class="desc-cell">{{ row.description }}</div>
            </template>
          </el-table-column>
          <el-table-column label="当前值" min-width="180">
            <template #default="{ row }">
              <el-select
                v-if="row.options.length"
                v-model="draft[row.key]"
                size="small"
                class="value-input"
              >
                <el-option v-for="opt in row.options" :key="opt" :label="opt" :value="opt" />
              </el-select>
              <el-input-number
                v-else
                v-model="draft[row.key]"
                size="small"
                class="value-input"
                :min="row.minimum ?? undefined"
                :max="row.maximum ?? undefined"
                :precision="row.valueType === 'int' ? 0 : 2"
                :step="row.valueType === 'int' ? 1 : 0.05"
                controls-position="right"
              />
            </template>
          </el-table-column>
          <el-table-column label="来源" width="100" align="center">
            <template #default="{ row }">
              <el-tag :type="row.source === 'env' ? 'success' : 'info'" size="small">
                {{ row.source === 'env' ? '已配置' : '默认' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="范围" min-width="150">
            <template #default="{ row }">
              <span class="range-cell">
                {{ row.options.length ? row.options.join(' / ') : `${row.minimum ?? '—'} ~ ${row.maximum ?? '—'}` }}
              </span>
            </template>
          </el-table-column>
        </el-table>
      </div>
      <el-empty v-if="!loading && items.length === 0" description="暂无可配置参数" />
    </el-card>

    <el-card shadow="never" class="table-card audit-card">
      <template #header>
        <div class="card-header">
          <span>变更审计</span>
          <el-button link type="primary" size="small" @click="load">刷新</el-button>
        </div>
      </template>
      <el-table :data="audit" stripe border style="width: 100%" max-height="360">
        <el-table-column prop="configKey" label="参数" min-width="220" show-overflow-tooltip />
        <el-table-column label="变更" min-width="220">
          <template #default="{ row }">
            <span>{{ row.oldValue ?? '（默认）' }}</span>
            <span class="arrow"> → </span>
            <span class="new-value">{{ row.newValue }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="operator" label="操作人" width="120" />
        <el-table-column label="时间" min-width="200" show-overflow-tooltip>
          <template #default="{ row }">{{ formatTime(row.changedAt) }}</template>
        </el-table-column>
      </el-table>
      <el-empty v-if="audit.length === 0" description="暂无变更记录" />
    </el-card>
  </section>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { fetchConfig, updateConfig } from '../api'
import { formatTime } from '../utils/time'

const loading = ref(false)
const saving = ref(false)
const items = ref([])
const audit = ref([])
const draft = reactive({})
const original = reactive({})

const groups = computed(() => [...new Set(items.value.map((i) => i.group))])
const grouped = computed(() => {
  const result = {}
  for (const item of items.value) {
    ;(result[item.group] ||= []).push(item)
  }
  return result
})
const dirty = computed(() => Object.keys(draft).some((key) => String(draft[key]) !== String(original[key])))

function apply(data) {
  items.value = data.items || []
  audit.value = data.audit || []
  for (const key of Object.keys(draft)) delete draft[key]
  for (const key of Object.keys(original)) delete original[key]
  for (const item of items.value) {
    const num = item.valueType === 'int' ? Number(item.value) : item.valueType === 'float' ? Number(item.value) : item.value
    draft[item.key] = Number.isNaN(num) ? item.value : num
    original[item.key] = draft[item.key]
  }
}

async function load() {
  loading.value = true
  try {
    const res = await fetchConfig()
    apply(res.data)
  } catch (err) {
    ElMessage.error(err?.message || '配置加载失败')
  } finally {
    loading.value = false
  }
}

async function save() {
  saving.value = true
  try {
    const values = {}
    for (const key of Object.keys(draft)) {
      if (String(draft[key]) !== String(original[key])) values[key] = String(draft[key])
    }
    await updateConfig(values)
    ElMessage.success('配置已保存并生效')
    await load()
  } catch (err) {
    ElMessage.error(err?.message || '保存失败')
  } finally {
    saving.value = false
  }
}

load()
</script>

<style scoped>
.page-heading { margin-bottom: 20px; display: flex; justify-content: space-between; align-items: center; }
.eyebrow { margin: 0 0 8px; color: #2f6feb; font-size: 13px; letter-spacing: .08em; }
h1 { margin: 0; font-size: 26px; }
.subtitle { margin: 8px 0 0; color: #8a8f99; font-size: 14px; }
.table-card { border-radius: 10px; margin-bottom: 18px; }
.config-group { margin-bottom: 20px; }
.group-title { font-size: 15px; font-weight: 500; margin: 0 0 10px; color: #303133; }
.key-cell { font-family: monospace; font-size: 13px; }
.desc-cell { color: #8a8f99; font-size: 12px; margin-top: 2px; }
.value-input { width: 100%; }
.range-cell { color: #8a8f99; font-size: 12px; }
.audit-card .card-header { display: flex; justify-content: space-between; align-items: center; }
.arrow { color: #8a8f99; }
.new-value { color: #2f6feb; font-weight: 500; }
</style>
