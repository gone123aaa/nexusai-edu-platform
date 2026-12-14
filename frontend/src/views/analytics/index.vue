<template>
  <div>
    <site-header />
    <main class="analytics-page">
      <header class="yj-heading analytics-heading">
        <h1>学情看板</h1>
        <div class="actions">
          <el-button @click="router.push('/my-courses')">返回我的课程</el-button>
        </div>
      </header>

      <div v-if="errorMessage" class="result-state" role="alert">
        <p>{{ errorMessage }}</p>
        <el-button type="primary" @click="loadOverview">重新加载</el-button>
      </div>

      <div v-else v-loading="loading && !!profile" class="dashboard" :aria-busy="loading">
        <!-- 首次加载尚无数据时只显示加载提示，避免把「还没查到」渲染成 0 或「暂无」。 -->
        <div v-if="loading && !profile" class="result-state loading" role="status">
          <p>正在加载学情数据…</p>
        </div>

        <div v-else-if="!loading && !hasAnyData" class="result-state empty">
          <el-icon class="state-icon"><DataAnalysis /></el-icon>
          <p>还没有学情数据</p>
          <p class="state-hint">完成自主练习或章节考试后，这里会生成学习画像、掌握度趋势与薄弱点。</p>
        </div>

        <template v-else>
          <section class="metrics" aria-label="学习画像">
            <div class="metric">
              <dt>已购课程</dt>
              <dd><strong>{{ profile?.purchasedCourseCount ?? 0 }}</strong> 门</dd>
            </div>
            <div class="metric">
              <dt>已完成视频</dt>
              <dd>
                <strong>{{ profile?.completedVideoCount ?? 0 }}</strong>
                / {{ profile?.totalVideoCount ?? 0 }} 个
              </dd>
            </div>
            <div class="metric">
              <dt>整体正确率</dt>
              <dd><strong>{{ formatPercent(profile?.overallAccuracy) }}</strong></dd>
            </div>
            <div class="metric">
              <dt>主观题均分</dt>
              <dd><strong>{{ formatPercent(profile?.subjectiveAverageScore) }}</strong></dd>
            </div>
            <div class="metric">
              <dt>最近活跃</dt>
              <dd><strong class="date-strong">{{ formatDateTime(profile?.lastActiveAt) }}</strong></dd>
            </div>
          </section>

          <section class="panel" aria-labelledby="trend-title">
            <div class="panel-head">
              <div>
                <h2 id="trend-title">掌握度趋势</h2>
                <p class="panel-note">
                  按课程 × 日期展示已判分作答的正确率
                  <span v-if="chartModel.foldedCount">
                    ；仅展示前 8 门课程，「其他课程」为其余课程的加权平均
                  </span>
                  <span v-if="chartModel.hasData">；折线跨过无作答日期，仅连接实际作答点</span>
                </p>
              </div>
            </div>

            <div v-if="chartModel.hasData" class="chart-wrap">
              <div
                ref="chartEl"
                class="trend-chart"
                role="img"
                :aria-label="trendAriaLabel"
              ></div>

              <details class="data-table">
                <summary>查看数据表</summary>
                <div class="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th scope="col">日期</th>
                        <th scope="col">课程</th>
                        <th scope="col">正确率</th>
                        <th scope="col">样本数</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="(point, index) in trendRows" :key="`${point.courseId}-${point.date}-${index}`">
                        <td>{{ point.date }}</td>
                        <td class="cell-title">{{ point.courseTitle || point.courseId }}</td>
                        <td>{{ formatPercent(point.accuracy) }}</td>
                        <td>{{ point.gradedAnswerCount }}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </details>
            </div>

            <div v-else class="section-empty">
              暂无已判分作答，完成练习或考试后显示趋势。
            </div>
          </section>

          <section class="panel" aria-labelledby="weak-title">
            <h2 id="weak-title">薄弱点</h2>
            <p class="panel-note">课程正确率低于 60% 时列为薄弱点，最多 3 条</p>

            <ul v-if="weakPoints.length" class="weak-list">
              <li v-for="point in weakPoints" :key="point.courseId" class="weak-item">
                <div class="weak-head">
                  <h3>{{ point.courseTitle || point.courseId }}</h3>
                  <span class="weak-accuracy">{{ formatPercent(point.accuracy) }}</span>
                </div>
                <div class="weak-bar" aria-hidden="true">
                  <span :style="{ width: barWidth(point.accuracy) }"></span>
                </div>
                <p class="weak-attribution">{{ point.attribution }}</p>
              </li>
            </ul>

            <div v-else class="section-empty">暂无明显薄弱点。</div>
          </section>
        </template>
      </div>
    </main>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { DataAnalysis } from '@element-plus/icons-vue'
import * as echarts from 'echarts/core'
import { LineChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

import SiteHeader from '@/components/SiteHeader.vue'
import { getStudentOverview } from '@/api/analytics'
import { useUserStore } from '@/stores/user'
import {
  buildTrendChart,
  formatDateTime,
  formatPercent,
  resolveEndLabelVisibility,
  truncateLabel
} from './chartData'

echarts.use([LineChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer])

// 分类色按固定顺序使用（已跑 dataviz 校验脚本，白底通过）；「其他课程」用中性灰。
const SERIES_COLORS = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647']
const OTHER_COLOR = '#8A857B'
const AXIS_TEXT = '#5F5C55'
const AXIS_LINE = '#C2C2C2'
const GRID_LINE = '#E7E7E7'

const router = useRouter()
const userStore = useUserStore()

const loading = ref(true)
const errorMessage = ref('')
const profile = ref(null)
const trend = ref([])
const weakPoints = ref([])
const chartEl = ref(null)

let chart = null
let resizeObserver = null

const chartModel = computed(() => buildTrendChart(trend.value))
const hasAnyData = computed(
  () =>
    Number(profile.value?.purchasedCourseCount || 0) > 0 ||
    trend.value.length > 0 ||
    weakPoints.value.length > 0
)
const trendRows = computed(() =>
  [...trend.value].sort(
    (a, b) => a.date.localeCompare(b.date) || String(a.courseId).localeCompare(String(b.courseId))
  )
)
const trendAriaLabel = computed(
  () =>
    `掌握度趋势折线图，共 ${chartModel.value.series.length} 条课程曲线、${chartModel.value.dates.length} 个日期，纵轴为 0–100% 正确率`
)

function emptyProfile() {
  return {
    purchasedCourseCount: 0,
    completedVideoCount: 0,
    totalVideoCount: 0,
    overallAccuracy: null,
    subjectiveAverageScore: null,
    lastActiveAt: null
  }
}

function barWidth(accuracy) {
  const value = Number(accuracy) * 100
  if (!Number.isFinite(value)) return '2%'
  return `${Math.min(100, Math.max(2, value))}%`
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => {
    if (char === '&') return '&amp;'
    if (char === '<') return '&lt;'
    if (char === '>') return '&gt;'
    if (char === '"') return '&quot;'
    return '&#39;'
  })
}

function formatTooltip(params, model) {
  const rows = params.filter((param) => param.data !== null && param.data !== undefined)
  if (!rows.length) return ''
  const date = model.dates[rows[0].dataIndex] || rows[0].axisValue || ''
  const lines = rows.map((param) => {
    const raw = param.data ?? param.value
    const value = typeof raw === 'object' ? raw.value : raw
    const count = typeof raw === 'object' ? raw.count : 0
    const color = param.color || AXIS_TEXT
    return (
      '<div style="display:flex;align-items:center;gap:6px;line-height:1.9;color:#3B3935;">' +
      `<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${color};"></span>` +
      `<span>${escapeHtml(param.seriesName)}</span>` +
      `<strong style="margin-left:auto;color:#1F1E1C;">${Number(value).toFixed(1)}%</strong>` +
      `<span style="color:#8A857B;">样本 ${count} 题</span>` +
      '</div>'
    )
  })
  return (
    `<div style="font-weight:600;color:#1F1E1C;margin-bottom:6px;">${escapeHtml(date)}</div>` +
    lines.join('')
  )
}

function buildOption(model) {
  const showLegend = model.series.length > 1
  const showEndLabel = model.series.length <= 4
  const endLabelFlags = resolveEndLabelVisibility(model.series)

  return {
    color: [...SERIES_COLORS, OTHER_COLOR],
    animationDuration: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 300,
    grid: {
      left: 8,
      right: showEndLabel ? 112 : 24,
      top: showLegend ? 46 : 16,
      bottom: 8,
      containLabel: true
    },
    legend: showLegend
      ? {
          top: 4,
          right: 8,
          type: 'scroll',
          icon: 'roundRect',
          itemWidth: 14,
          itemHeight: 4,
          itemGap: 14,
          textStyle: { color: AXIS_TEXT, fontSize: 12 }
        }
      : { show: false },
    tooltip: {
      confine: true,
      trigger: 'axis',
      axisPointer: { type: 'line', lineStyle: { color: AXIS_LINE, width: 1 } },
      backgroundColor: '#FFFFFF',
      borderColor: '#E5E0D5',
      padding: [10, 12],
      textStyle: { color: '#1F1E1C', fontSize: 12 },
      formatter: (params) => formatTooltip(params, model)
    },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: model.dates.map((date) => date.slice(5)),
      axisLine: { lineStyle: { color: AXIS_LINE } },
      axisTick: { show: false },
      axisLabel: { color: AXIS_TEXT, fontSize: 12 }
    },
    yAxis: {
      type: 'value',
      min: 0,
      max: 100,
      interval: 25,
      axisLabel: { color: AXIS_TEXT, fontSize: 12, formatter: '{value}%' },
      splitLine: { lineStyle: { color: GRID_LINE } },
      axisLine: { show: false }
    },
    series: model.series.map((item, index) => {
      const color = item.isOther ? OTHER_COLOR : SERIES_COLORS[index]
      return {
        name: item.name,
        type: 'line',
        data: item.data,
        symbol: 'circle',
        symbolSize: 8,
        // 缺失日期不补点、不补值，只让折线跨过空档连接实际作答点。
        connectNulls: true,
        lineStyle: { width: 2, color },
        itemStyle: { color, borderColor: '#FFFFFF', borderWidth: 2 },
        endLabel:
          showEndLabel && !item.isOther && endLabelFlags[index]
            ? {
                show: true,
                // 课程名可能很长，截断后完整名称仍可在 tooltip 中查看。
                formatter: () => truncateLabel(item.name),
                color: '#3B3935',
                fontSize: 12,
                distance: 8
              }
            : { show: false },
        emphasis: { focus: 'series' }
      }
    })
  }
}

function renderChart() {
  const model = chartModel.value
  if (!model.hasData || !chartEl.value) {
    if (chart) {
      chart.dispose()
      chart = null
    }
    return
  }
  if (!chart) {
    chart = echarts.init(chartEl.value)
    resizeObserver?.disconnect()
    if (typeof ResizeObserver !== 'undefined') {
      resizeObserver = new ResizeObserver(() => chart?.resize())
      resizeObserver.observe(chartEl.value)
    }
  }
  chart.setOption(buildOption(model), true)
  chart.resize()
}

async function loadOverview() {
  const studentId = userStore.userInfo?.id
  if (!studentId) {
    loading.value = false
    errorMessage.value = '无法识别当前学员，请重新登录后重试。'
    return
  }

  loading.value = true
  errorMessage.value = ''
  try {
    const res = await getStudentOverview(studentId)
    const data = res.data || {}
    profile.value = data.profile || emptyProfile()
    // 缺日期的脏点无法上图表或数据表，直接跳过，避免整页渲染报错。
    trend.value = Array.isArray(data.masteryTrend)
      ? data.masteryTrend.filter((point) => point && point.date)
      : []
    weakPoints.value = Array.isArray(data.weakPoints) ? data.weakPoints : []
    await nextTick()
    renderChart()
  } catch (error) {
    profile.value = emptyProfile()
    trend.value = []
    weakPoints.value = []
    errorMessage.value = error?.message || '学情数据加载失败，请稍后重试。'
    renderChart()
  } finally {
    loading.value = false
  }
}

onMounted(loadOverview)

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  resizeObserver = null
  chart?.dispose()
  chart = null
})
</script>

<style scoped>
.analytics-page {
  background: var(--claude-bg);
  max-width: 1100px;
  min-height: calc(100vh - 61px);
  margin: 0 auto;
  padding: 40px 32px 64px;
  color: var(--claude-ink);
}
.analytics-heading {
  align-items: flex-end;
  margin-bottom: 20px;
  padding: 28px 30px;
  border: 1px solid var(--claude-border);
  border-radius: 8px;
  background: var(--claude-surface);
}
.eyebrow {
  margin: 0 0 10px;
  color: var(--claude-accent);
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 0.08em;
}
h1 {
  margin: 0;
  font-size: clamp(28px, 4vw, 38px);
}
.subtitle {
  color: var(--claude-muted);
  line-height: 1.6;
  font-size: 14px;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
.actions .el-button {
  margin: 0;
}
.dashboard {
  min-height: 220px;
}
.metrics {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 14px;
  margin: 0 0 18px;
}
.metric {
  min-width: 0;
  overflow-wrap: anywhere;
  box-shadow: var(--surface-shadow);
  padding: 18px 20px;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 8px;
}
.metric dt {
  color: var(--claude-muted);
  font-size: 13px;
}
.metric dd {
  margin: 8px 0 0;
  color: var(--claude-muted);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
.metric strong {
  color: var(--claude-ink);
  font-size: clamp(22px, 2.4vw, 28px);
  font-weight: 600;
}
.metric strong.date-strong {
  font-size: clamp(15px, 1.6vw, 18px);
}
.panel {
  margin-bottom: 16px;
  padding: 22px 24px;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 8px;
}
.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}
h2 {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
}
.panel-note {
  margin: 8px 0 0;
  color: var(--claude-muted);
  font-size: 12px;
  line-height: 1.6;
}
.chart-wrap {
  margin-top: 18px;
}
.trend-chart {
  width: 100%;
  height: clamp(245px, 41vh, 320px);
}
.data-table {
  margin-top: 14px;
  border-top: 1px solid var(--claude-border);
  padding-top: 10px;
}
.data-table summary {
  cursor: pointer;
  color: var(--claude-muted);
  font-size: 13px;
  user-select: none;
}
.data-table summary:hover {
  color: var(--claude-ink);
}
.table-scroll {
  max-height: 260px;
  margin-top: 10px;
  overflow: auto;
}
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
th,
td {
  padding: 8px 10px;
  border-bottom: 1px solid var(--claude-border);
  text-align: left;
  white-space: nowrap;
}
th {
  color: var(--claude-muted);
  font-weight: 500;
  background: var(--claude-surface);
  position: sticky;
  top: 0;
}
.cell-title {
  white-space: normal;
}
.section-empty {
  margin-top: 16px;
  padding: 26px 18px;
  border: 1px dashed var(--claude-border);
  border-radius: 8px;
  color: var(--claude-muted);
  font-size: 14px;
  text-align: center;
}
.weak-list {
  display: grid;
  gap: 12px;
  margin: 16px 0 0;
  padding: 0;
  list-style: none;
}
.weak-item {
  padding: 16px 18px;
  border: 1px solid var(--claude-border);
  border-radius: 8px;
  background: var(--claude-bg);
}
.weak-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
}
.weak-head h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  overflow-wrap: anywhere;
}
.weak-accuracy {
  color: var(--claude-accent-ink);
  font-size: 15px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.weak-bar {
  height: 4px;
  margin: 10px 0 12px;
  border-radius: 999px;
  background: var(--claude-surface);
  overflow: hidden;
}
.weak-bar span {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: var(--claude-accent);
}
.weak-attribution {
  margin: 0;
  color: var(--claude-muted);
  font-size: 13px;
  line-height: 1.7;
}
.result-state {
  padding: 36px 20px;
  background: var(--claude-card);
  border: 1px solid var(--claude-border);
  border-radius: 8px;
  color: var(--claude-muted);
  text-align: center;
}
.result-state p {
  margin: 0 0 12px;
}
.result-state .state-icon {
  font-size: 26px;
  color: var(--claude-muted);
}
.result-state.empty p {
  margin: 12px 0 6px;
  color: var(--claude-ink);
  font-size: 16px;
}
.result-state .state-hint {
  color: var(--claude-muted);
  font-size: 13px;
}
@media (max-width: 900px) {
  .metrics {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
@media (max-width: 640px) {
  .analytics-page {
    padding: 18px 14px 48px;
  }
  .analytics-heading {
    align-items: flex-start;
    flex-direction: column;
    gap: 12px;
    padding: 18px 16px;
  }
  .actions {
    width: 100%;
  }
  .actions .el-button {
    flex: 1;
    min-height: 38px;
  }
  .metrics {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .trend-chart {
    height: 240px;
  }
}
</style>
