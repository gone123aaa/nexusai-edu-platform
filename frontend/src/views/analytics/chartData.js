// 学情图表数据整理（纯函数，便于单独验证）。
// 输入契约中的 masteryTrend 点，输出 ECharts 需要的日期轴与课程系列。
const MAX_COURSE_SERIES = 8

// 端点标签防重叠阈值（百分点）：同一结束日期上，两条线的终点值相差小于该值
// 时视为标签会重叠，只保留排序靠前的标签。ECharts 的 labelLayout 不作用于
// line.endLabel，因此在这里做确定性判断。
const END_LABEL_MIN_GAP = 6

/** 把 0–1 比率格式化为百分比，无数据返回「—」。 */
export function formatPercent(value, digits = 1) {
  if (value === null || value === undefined) return '—'
  const number = Number(value)
  if (!Number.isFinite(number)) return '—'
  return `${(number * 100).toFixed(digits)}%`
}

/** 截断过长的系列名，避免折线尾标签被画布边缘裁切；完整名称仍保留在 tooltip 中。 */
export function truncateLabel(name, maxLength = 8) {
  const text = String(name ?? '')
  if (text.length <= maxLength) return text
  return `${text.slice(0, maxLength)}…`
}

/** 把 UTC ISO 时间格式化为浏览器本地时间（国内即 UTC+8），无值返回「—」。 */
export function formatDateTime(iso) {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  const pad = (value) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

/**
 * 整理掌握度趋势：每个课程一条折线，缺失日期留空。
 * 课程按 courseId 固定排序，保证颜色不随样本量排名变化；
 * 超过 8 门时，其余课程按日期合并为灰色「其他课程」加权正确率。
 */
export function buildTrendChart(points = []) {
  const byCourse = new Map()
  const dates = new Set()

  for (const point of points) {
    if (!point?.date) continue
    const courseId = String(point.courseId ?? '')
    if (!byCourse.has(courseId)) {
      byCourse.set(courseId, { courseId, title: '', points: [] })
    }
    const entry = byCourse.get(courseId)
    if (!entry.title && point.courseTitle) {
      entry.title = point.courseTitle
    }
    entry.points.push(point)
    dates.add(point.date)
  }

  const courses = [...byCourse.values()].sort((a, b) => a.courseId.localeCompare(b.courseId))
  const shown = courses.slice(0, MAX_COURSE_SERIES)
  const folded = courses.slice(MAX_COURSE_SERIES)
  const dateList = [...dates].sort()

  const series = shown.map((course) => ({
    name: course.title || course.courseId,
    courseId: course.courseId,
    isOther: false,
    data: dateList.map((date) => coursePoint(course.points, date))
  }))

  if (folded.length) {
    series.push({
      name: '其他课程',
      courseId: '',
      isOther: true,
      data: dateList.map((date) => foldedPoint(folded, date))
    })
  }

  return {
    dates: dateList,
    series,
    foldedCount: folded.length,
    hasData: dateList.length > 0
  }
}

/**
 * 计算每条系列是否显示右侧端点标签。
 * 同一结束日期上，若与前一条已保留系列的终点值相差小于 minGap 个百分点，
 * 判定为会重叠并隐藏；不同日期或间距足够时都保留。「其他课程」不显示标签。
 */
export function resolveEndLabelVisibility(series = [], minGap = END_LABEL_MIN_GAP) {
  const keptByDate = new Map()
  return series.map((item) => {
    if (!item || item.isOther) return false
    const last = lastVisiblePoint(item.data)
    if (!last) return false
    const kept = keptByDate.get(last.date) ?? []
    const overlaps = kept.some((value) => Math.abs(value - last.value) < minGap)
    if (!overlaps) kept.push(last.value)
    keptByDate.set(last.date, kept)
    return !overlaps
  })
}

function lastVisiblePoint(data = []) {
  for (let index = data.length - 1; index >= 0; index -= 1) {
    const point = data[index]
    const value = Number(point?.value)
    if (point && Number.isFinite(value)) {
      return { value, date: point.date }
    }
  }
  return null
}

function coursePoint(points, date) {
  const point = points.find((item) => item.date === date)
  if (!point) return null
  return {
    value: toPercent(point.accuracy),
    count: Number(point.gradedAnswerCount) || 0,
    date
  }
}

function foldedPoint(courses, date) {
  let weighted = 0
  let count = 0
  for (const course of courses) {
    const point = course.points.find((item) => item.date === date)
    if (!point) continue
    const sample = Number(point.gradedAnswerCount) || 0
    weighted += Number(point.accuracy) * sample
    count += sample
  }
  if (!count) return null
  return { value: toPercent(weighted / count), count, date }
}

function toPercent(value) {
  const number = Number(value)
  if (!Number.isFinite(number)) return null
  return Number((number * 100).toFixed(1))
}
