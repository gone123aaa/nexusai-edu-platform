// 等待弹窗纯函数的回归用例（node:test）。
// 运行：cd frontend && node --test src/views/practice/components/progressStages.test.js
import test from 'node:test'
import assert from 'node:assert/strict'

import {
  COMFORT_THRESHOLD,
  formatElapsed,
  needComfort,
  stageStates,
  stagesFor
} from './progressStages.js'

test('formatElapsed: 60 秒内显示秒，超过 60 秒显示分与秒', () => {
  assert.equal(formatElapsed(0), '已等待 0 秒')
  assert.equal(formatElapsed(9), '已等待 9 秒')
  assert.equal(formatElapsed(59), '已等待 59 秒')
  assert.equal(formatElapsed(60), '已等待 1 分 0 秒')
  assert.equal(formatElapsed(75), '已等待 1 分 15 秒')
  assert.equal(formatElapsed(125), '已等待 2 分 5 秒')
})

test('formatElapsed: 空值、负数与非法值按 0 秒处理', () => {
  assert.equal(formatElapsed(null), '已等待 0 秒')
  assert.equal(formatElapsed(undefined), '已等待 0 秒')
  assert.equal(formatElapsed(-10), '已等待 0 秒')
  assert.equal(formatElapsed('not-a-number'), '已等待 0 秒')
})

test('stagesFor: 三种场景阶段数正确，未知场景回落到自主练习', () => {
  assert.equal(stagesFor('practice').length, 3)
  assert.equal(stagesFor('exam').length, 3)
  assert.equal(stagesFor('grading').length, 2)
  assert.deepEqual(stagesFor('unknown'), stagesFor('practice'))
})

test('stageStates: 自主练习按 0/3/20 秒阈值平滑推进，已完成打勾、当前旋转、其余待办', () => {
  assert.deepEqual(
    stageStates('practice', 0).map((s) => s.state),
    ['active', 'pending', 'pending']
  )
  assert.deepEqual(
    stageStates('practice', 5).map((s) => s.state),
    ['done', 'active', 'pending']
  )
  assert.deepEqual(
    stageStates('practice', 25).map((s) => s.state),
    ['done', 'done', 'active']
  )
  // 最后一步在接口返回前持续保持进行中
  assert.deepEqual(
    stageStates('practice', 300).map((s) => s.state),
    ['done', 'done', 'active']
  )
})

test('stageStates: 章节考试按 0/3/25 秒阈值，批改按 0/3 秒阈值', () => {
  assert.deepEqual(
    stageStates('exam', 30).map((s) => s.state),
    ['done', 'done', 'active']
  )
  assert.deepEqual(
    stageStates('grading', 0).map((s) => s.state),
    ['active', 'pending']
  )
  assert.deepEqual(
    stageStates('grading', 10).map((s) => s.state),
    ['done', 'active']
  )
})

test('needComfort: 达到阈值才显示安抚文案', () => {
  assert.equal(needComfort(COMFORT_THRESHOLD - 1), false)
  assert.equal(needComfort(COMFORT_THRESHOLD), true)
  assert.equal(needComfort(100), true)
  assert.equal(needComfort(null), false)
})
