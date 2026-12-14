import test from 'node:test'
import assert from 'node:assert/strict'

import { GENERATE_BUSY_MESSAGE, hasQuestions, resolveErrorMessage } from './generateError.js'

test('hasQuestions: 空题目/缺失题目均判为无效（不得进入作答页）', () => {
  assert.equal(hasQuestions({ questions: [] }), false)
  assert.equal(hasQuestions({ questions: undefined }), false)
  assert.equal(hasQuestions({}), false)
  assert.equal(hasQuestions(null), false)
  assert.equal(hasQuestions('questions'), false)
})

test('hasQuestions: 至少一道题判为有效', () => {
  assert.equal(hasQuestions({ questions: [{ questionId: 'q1' }] }), true)
  assert.equal(hasQuestions({ questions: [{}, {}] }), true)
})

test('resolveErrorMessage: 有后端文案时用后端文案', () => {
  assert.equal(resolveErrorMessage('模型服务暂时不可用'), '模型服务暂时不可用')
})

test('resolveErrorMessage: 空串/空白/非字符串回退到统一繁忙文案', () => {
  assert.equal(resolveErrorMessage(''), GENERATE_BUSY_MESSAGE)
  assert.equal(resolveErrorMessage('   '), GENERATE_BUSY_MESSAGE)
  assert.equal(resolveErrorMessage(null), GENERATE_BUSY_MESSAGE)
  assert.equal(resolveErrorMessage(undefined), GENERATE_BUSY_MESSAGE)
  assert.equal(resolveErrorMessage(123), GENERATE_BUSY_MESSAGE)
})
