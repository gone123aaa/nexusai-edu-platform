// 自主练习 / 章节考试作答草稿（纯前端暂存，不动后端契约与数据库）。
// 首次中途退出记录 firstExitedAt；再次退出沿用该时间，15 分钟内可在练习记录继续作答。
const DRAFT_PREFIX = 'practice_draft_'
export const DRAFT_TTL_MS = 15 * 60 * 1000

function store() {
  return typeof localStorage === 'undefined' ? null : localStorage
}

export function draftKey(practiceId) {
  return `${DRAFT_PREFIX}${practiceId}`
}

export function getDraft(practiceId) {
  const s = store()
  if (!s || !practiceId) return null
  try {
    return JSON.parse(s.getItem(draftKey(practiceId)) || 'null')
  } catch {
    return null
  }
}

// 保存草稿：第一次退出写入 firstExitedAt，之后退出沿用首次时间，倒计时不刷新。
export function saveDraft(session) {
  const s = store()
  if (!s || !session?.practiceId) return null
  const previous = getDraft(session.practiceId)
  const firstExitedAt = previous?.firstExitedAt || session.firstExitedAt || Date.now()
  const draft = {
    practiceId: session.practiceId,
    sessionType: session.sessionType || 'practice',
    courseTitle: session.courseTitle || '',
    questions: Array.isArray(session.questions) ? session.questions : [],
    answers: session.answers && typeof session.answers === 'object' ? session.answers : {},
    warnings: Array.isArray(session.warnings) ? session.warnings : [],
    totalDurationSeconds: Number(session.totalDurationSeconds || 0),
    firstExitedAt
  }
  try {
    s.setItem(draftKey(session.practiceId), JSON.stringify(draft))
  } catch {
    return null
  }
  return draft
}

export function listDrafts() {
  const s = store()
  if (!s) return []
  const result = []
  try {
    for (let i = 0; i < s.length; i += 1) {
      const key = s.key(i)
      if (!key || !key.startsWith(DRAFT_PREFIX)) continue
      const draft = JSON.parse(s.getItem(key) || 'null')
      if (draft?.practiceId) result.push(draft)
    }
  } catch {
    return result
  }
  return result
}

export function clearDraft(practiceId) {
  const s = store()
  if (s && practiceId) s.removeItem(draftKey(practiceId))
}

// 清理已超过 15 分钟的草稿，避免 localStorage 长期累积（返回本次清理条数）。
export function clearExpiredDrafts(now = Date.now()) {
  const expired = listDrafts().filter((d) => isDraftExpired(d, now))
  for (const d of expired) clearDraft(d.practiceId)
  return expired.length
}

export function isDraftExpired(draft, now = Date.now()) {
  if (!draft?.firstExitedAt) return true
  return now - Number(draft.firstExitedAt) >= DRAFT_TTL_MS
}

export function remainingMs(draft, now = Date.now()) {
  if (!draft?.firstExitedAt) return 0
  return Math.max(0, Number(draft.firstExitedAt) + DRAFT_TTL_MS - now)
}

export function formatRemaining(ms) {
  const total = Math.max(0, Math.ceil(Number(ms || 0) / 1000))
  const minutes = Math.floor(total / 60)
  const seconds = total % 60
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`
}
