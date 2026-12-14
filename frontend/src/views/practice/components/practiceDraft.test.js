// 作答草稿纯逻辑回归用例（node:test）。
// 运行：cd frontend && node --test src/views/practice/components/practiceDraft.test.js
import test from 'node:test'
import assert from 'node:assert/strict'

class MemoryStorage {
  constructor() {
    this.map = new Map()
  }
  get length() {
    return this.map.size
  }
  key(i) {
    return [...this.map.keys()][i] ?? null
  }
  getItem(k) {
    return this.map.has(k) ? this.map.get(k) : null
  }
  setItem(k, v) {
    this.map.set(String(k), String(v))
  }
  removeItem(k) {
    this.map.delete(k)
  }
  clear() {
    this.map.clear()
  }
}

globalThis.localStorage = new MemoryStorage()

const {
  DRAFT_TTL_MS,
  clearDraft,
  clearExpiredDrafts,
  formatRemaining,
  getDraft,
  isDraftExpired,
  listDrafts,
  remainingMs,
  saveDraft
} = await import('./practiceDraft.js')

function baseSession(overrides = {}) {
  return {
    practiceId: 'p-1',
    sessionType: 'practice',
    courseTitle: '测试课程',
    questions: [{ questionId: 'q1' }],
    answers: { q1: ['A'] },
    warnings: [],
    totalDurationSeconds: 0,
    ...overrides
  }
}

test('saveDraft: 首次退出写入 firstExitedAt，再次退出沿用首次时间（倒计时不刷新）', () => {
  globalThis.localStorage.clear()
  const first = saveDraft(baseSession())
  assert.ok(first.firstExitedAt)

  const later = saveDraft(baseSession({ answers: { q1: ['B'] } }))
  assert.equal(later.firstExitedAt, first.firstExitedAt)
  assert.deepEqual(later.answers, { q1: ['B'] })
})

test('saveDraft: 显式传入 firstExitedAt 时以首次为准，不被新值覆盖', () => {
  globalThis.localStorage.clear()
  saveDraft(baseSession({ firstExitedAt: 1000 }))
  const later = saveDraft(baseSession({ firstExitedAt: 999999 }))
  assert.equal(later.firstExitedAt, 1000)
})

test('listDrafts / clearDraft: 列出草稿并在清除后移除', () => {
  globalThis.localStorage.clear()
  saveDraft(baseSession())
  saveDraft(baseSession({ practiceId: 'p-2', sessionType: 'chapter_exam' }))
  assert.equal(listDrafts().length, 2)
  clearDraft('p-1')
  assert.equal(listDrafts().length, 1)
  assert.equal(getDraft('p-1'), null)
})

test('isDraftExpired / remainingMs: 以首次退出时间加 15 分钟为界', () => {
  const at = 100000
  const draft = { firstExitedAt: at }
  assert.equal(isDraftExpired(draft, at + DRAFT_TTL_MS - 1), false)
  assert.equal(isDraftExpired(draft, at + DRAFT_TTL_MS), true)
  assert.equal(remainingMs(draft, at + DRAFT_TTL_MS - 1000), 1000)
  assert.equal(remainingMs(draft, at + DRAFT_TTL_MS), 0)
  assert.equal(isDraftExpired({}), true)
})

test('formatRemaining: 剩余毫秒格式化为 mm:ss，非法值按 00:00', () => {
  assert.equal(formatRemaining(900000), '15:00')
  assert.equal(formatRemaining(65000), '01:05')
  assert.equal(formatRemaining(0), '00:00')
  assert.equal(formatRemaining(null), '00:00')
})

test('clearExpiredDrafts: 只清理超过 15 分钟的草稿', () => {
  globalThis.localStorage.clear()
  const now = 10000 + DRAFT_TTL_MS
  saveDraft(baseSession({ practiceId: 'fresh', firstExitedAt: now - 1000 }))
  saveDraft(baseSession({ practiceId: 'stale', firstExitedAt: 10000 }))
  const removed = clearExpiredDrafts(now)
  assert.equal(removed, 1)
  assert.equal(getDraft('fresh') !== null, true)
  assert.equal(getDraft('stale'), null)
})
