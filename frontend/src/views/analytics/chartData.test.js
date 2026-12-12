// 学情图表整理纯函数的回归用例（node:test）。
// 运行：cd frontend && node --test src/views/analytics/chartData.test.js
import test from 'node:test'
import assert from 'node:assert/strict'

import {
  buildTrendChart,
  formatDateTime,
  formatPercent,
  resolveEndLabelVisibility,
  truncateLabel
} from './chartData.js'

test('formatPercent: 比率转百分比，空值与非法值显示占位符', () => {
  assert.equal(formatPercent(0.6667), '66.7%')
  assert.equal(formatPercent(1), '100.0%')
  assert.equal(formatPercent(0), '0.0%')
  assert.equal(formatPercent(null), '—')
  assert.equal(formatPercent(undefined), '—')
  assert.equal(formatPercent('not-a-number'), '—')
})

test('formatDateTime: 非法或空时间显示占位符，合法时间输出本地格式', () => {
  assert.equal(formatDateTime(null), '—')
  assert.equal(formatDateTime('not-a-time'), '—')
  assert.match(formatDateTime('2026-12-10T03:20:00+00:00'), /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/)
})

test('truncateLabel: 长课程名截断并加省略号，短名与空值保持原样', () => {
  assert.equal(truncateLabel('第五模块: Transformer热身赛'), '第五模块: Tr…')
  assert.equal(truncateLabel('Python基础'), 'Python基础')
  assert.equal(truncateLabel('Python 基础'), 'Python 基…')
  assert.equal(truncateLabel('短名'), '短名')
  assert.equal(truncateLabel(null), '')
  assert.equal(truncateLabel(0), '0')
})

test('buildTrendChart: 按日期升序、按课程分组，缺失日期留空', () => {
  const model = buildTrendChart([
    { courseId: '2', courseTitle: 'B', date: '2026-12-06', accuracy: 0.5, gradedAnswerCount: 2 },
    { courseId: '1', courseTitle: 'A', date: '2026-12-05', accuracy: 0.25, gradedAnswerCount: 4 },
    { courseId: '1', courseTitle: 'A', date: '2026-12-06', accuracy: 1, gradedAnswerCount: 1 }
  ])

  assert.deepEqual(model.dates, ['2026-12-05', '2026-12-06'])
  assert.deepEqual(
    model.series.map((item) => item.name),
    ['A', 'B']
  )
  // A（courseId 1）在 12-05 有值、12-06 有值；B 只有 12-06，12-05 留 null。
  assert.equal(model.series[0].data[0].value, 25)
  assert.equal(model.series[0].data[1].value, 100)
  assert.equal(model.series[1].data[0], null)
  assert.equal(model.series[1].data[1].value, 50)
  assert.equal(model.foldedCount, 0)
  assert.equal(model.hasData, true)
})

test('buildTrendChart: 颜色顺序按 courseId 固定，不随输入顺序或样本量变化', () => {
  const large = { courseId: '9', courseTitle: '大样本课', date: '2026-12-05', accuracy: 0.9, gradedAnswerCount: 100 }
  const small = { courseId: '1', courseTitle: '小样本课', date: '2026-12-05', accuracy: 0.4, gradedAnswerCount: 1 }

  const forward = buildTrendChart([large, small])
  const backward = buildTrendChart([small, large])

  assert.deepEqual(
    forward.series.map((item) => item.name),
    ['小样本课', '大样本课']
  )
  assert.deepEqual(
    backward.series.map((item) => item.name),
    forward.series.map((item) => item.name)
  )
})

test('buildTrendChart: 超过 8 门课程折叠为「其他课程」加权正确率', () => {
  const points = Array.from({ length: 10 }, (_, index) => ({
    courseId: String(index).padStart(2, '0'),
    courseTitle: `课程${index}`,
    date: '2026-12-05',
    accuracy: index < 8 ? 0.5 : 0.25,
    gradedAnswerCount: index < 8 ? 2 : 4
  }))

  const model = buildTrendChart(points)

  assert.equal(model.series.length, 9)
  assert.equal(model.foldedCount, 2)
  const other = model.series.at(-1)
  assert.equal(other.name, '其他课程')
  assert.equal(other.isOther, true)
  // 两门折叠课程各 4 题、正确率 0.25 → 加权后仍是 25%。
  assert.equal(other.data[0].value, 25)
  assert.equal(other.data[0].count, 8)
})

test('resolveEndLabelVisibility: 同一结束日期的近距离端点只保留第一个标签', () => {
  const series = [
    { name: 'A', isOther: false, data: [null, { date: '2026-12-11', value: 50 }, null] },
    { name: 'B', isOther: false, data: [{ date: '2026-12-10', value: 75 }, { date: '2026-12-11', value: 53 }] },
    { name: 'C', isOther: false, data: [{ date: '2026-12-11', value: 80 }] }
  ]

  assert.deepEqual(resolveEndLabelVisibility(series), [true, false, true])
})

test('resolveEndLabelVisibility: 结束日期不同或间距足够时都显示', () => {
  const differentDates = [
    { name: 'A', isOther: false, data: [{ date: '2026-12-10', value: 50 }] },
    { name: 'B', isOther: false, data: [{ date: '2026-12-11', value: 50 }] }
  ]
  const farApart = [
    { name: 'A', isOther: false, data: [{ date: '2026-12-11', value: 30 }] },
    { name: 'B', isOther: false, data: [{ date: '2026-12-11', value: 70 }] }
  ]

  assert.deepEqual(resolveEndLabelVisibility(differentDates), [true, true])
  assert.deepEqual(resolveEndLabelVisibility(farApart), [true, true])
})

test('resolveEndLabelVisibility: 其他课程、空系列与无有效点不显示标签', () => {
  const series = [
    { name: '其他课程', isOther: true, data: [{ date: '2026-12-11', value: 50 }] },
    { name: '空系列', isOther: false, data: [null, null] },
    { name: '无数据', isOther: false, data: [] }
  ]

  assert.deepEqual(resolveEndLabelVisibility(series), [false, false, false])
})

test('buildTrendChart: 空输入与缺日期数据不产生图表', () => {
  assert.equal(buildTrendChart([]).hasData, false)
  assert.equal(buildTrendChart([{ courseId: '1', accuracy: 0.5 }]).hasData, false)
})
