// 自主练习任意起点连续选择单测（node:test）。
// 运行：cd frontend && node --test src/views/practice/components/selectionRange.test.js
import test from 'node:test'
import assert from 'node:assert/strict'

import {
  applySelectionChange,
  isVideoLocked,
  isVideoNext,
  selectedBounds
} from './selectionRange.js'

const ORDER = ['v1', 'v2', 'v3', 'v4', 'v5', 'v6']

test('未选任何视频时，所有小节均不锁定，可从任意小节开始', () => {
  const bounds = selectedBounds(ORDER, [])
  assert.equal(bounds, null)
  for (let i = 0; i < ORDER.length; i += 1) {
    assert.equal(isVideoLocked(i, bounds), false)
    assert.equal(isVideoNext(i, bounds), false)
  }

  const res = applySelectionChange(ORDER, [], ['v4'])
  assert.equal(res.rejected, false)
  assert.deepEqual(res.selected, ['v4'])
})

test('从中间小节开始后，左右紧邻小节高亮解锁，更远小节锁定', () => {
  const bounds = selectedBounds(ORDER, ['v3', 'v4'])
  assert.deepEqual(bounds, { minIdx: 2, maxIdx: 3 })

  // v1(0) 锁定，v2(1) 相邻高亮，v3(2)/v4(3) 已选未锁，v5(4) 相邻高亮，v6(5) 锁定
  assert.equal(isVideoLocked(0, bounds), true)
  assert.equal(isVideoLocked(1, bounds), false)
  assert.equal(isVideoNext(1, bounds), true)
  assert.equal(isVideoLocked(2, bounds), false)
  assert.equal(isVideoLocked(3, bounds), false)
  assert.equal(isVideoLocked(4, bounds), false)
  assert.equal(isVideoNext(4, bounds), true)
  assert.equal(isVideoLocked(5, bounds), true)
})

test('向前后相邻扩展均允许并保持有序；跳选被拒绝', () => {
  const leftExtend = applySelectionChange(ORDER, ['v3', 'v4'], ['v3', 'v4', 'v2'])
  assert.equal(leftExtend.rejected, false)
  assert.deepEqual(leftExtend.selected, ['v2', 'v3', 'v4'])

  const rightExtend = applySelectionChange(ORDER, ['v2', 'v3', 'v4'], ['v2', 'v3', 'v4', 'v5'])
  assert.equal(rightExtend.rejected, false)
  assert.deepEqual(rightExtend.selected, ['v2', 'v3', 'v4', 'v5'])

  const jump = applySelectionChange(ORDER, ['v3', 'v4'], ['v3', 'v4', 'v6'])
  assert.equal(jump.rejected, true)
  assert.deepEqual(jump.selected, ['v3', 'v4'])
})

test('取消首尾端点允许；取消区间中间项被拒绝以保持连续', () => {
  const removeStart = applySelectionChange(ORDER, ['v2', 'v3', 'v4'], ['v3', 'v4'])
  assert.equal(removeStart.rejected, false)
  assert.deepEqual(removeStart.selected, ['v3', 'v4'])

  const removeEnd = applySelectionChange(ORDER, ['v2', 'v3', 'v4'], ['v2', 'v3'])
  assert.equal(removeEnd.rejected, false)
  assert.deepEqual(removeEnd.selected, ['v2', 'v3'])

  const removeMiddle = applySelectionChange(ORDER, ['v2', 'v3', 'v4'], ['v2', 'v4'])
  assert.equal(removeMiddle.rejected, true)
  assert.deepEqual(removeMiddle.selected, ['v2', 'v3', 'v4'])

  const clearSingle = applySelectionChange(ORDER, ['v4'], [])
  assert.equal(clearSingle.rejected, false)
  assert.deepEqual(clearSingle.selected, [])
})
