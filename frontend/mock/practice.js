// 自主练习 / 章节考试 Mock（全程 Fake，联调口径）。
// 模块内维护会话状态，可完整走通 available-videos → start/chapter-exam → submit → history → detail。
// 数据结构严格对齐 docs/contracts/api/practice.md（D-13 前端题型枚举、D-24 时间、camelCase）。

const COURSE_TITLE = '第五模块：Transformer 热身赛'

const VIDEOS = [
  {
    videoId: '1949536597392482306',
    title: 'seq2seq模型架构',
    sort: 1,
    durationSeconds: 431.019,
    completed: true
  },
  {
    videoId: '1949536597392482307',
    title: 'Transformer训练原理（多头注意力机制）',
    sort: 2,
    durationSeconds: 780.5,
    completed: true
  },
  {
    videoId: '1949536597392482308',
    title: '位置编码与残差连接',
    sort: 3,
    // 三个视频合计约 2900 秒（48.3 分钟），落在 45–120 分钟区间，Mock 下可正常发起练习。
    durationSeconds: 1688.5,
    completed: true
  }
]

const INDEFINITE = {
  type: 'indefinite',
  stem: '关于 Transformer 的 Encoder 层，下列说法正确的是？',
  options: ['自注意力层后接前馈网络', '仅包含循环结构', '使用残差连接', '位置编码可缺省'],
  scenario: null,
  code: null
}
const CODE = {
  type: 'code',
  stem: '补全下方实现多头注意力的 Python 代码',
  options: [],
  scenario: null,
  code: 'def multi_head(___(1)___, heads):\n    return ___(2)___'
}
const ESSAY = {
  type: 'essay',
  stem: '简述自注意力机制的计算过程。',
  options: [],
  scenario: null,
  code: null
}
const SCENARIO = {
  type: 'scenario',
  stem: '作为算法工程师，如何为长文本场景选择注意力实现？',
  options: [],
  scenario: '角色：算法工程师；目标：为长文本选择合适注意力实现；约束：显存有限。',
  code: null
}

const REFERENCE = {
  [INDEFINITE.type]: [0, 2],
  [CODE.type]: ['num_heads', 'x.view(b, h, d, -1).transpose(1, 2)'],
  [ESSAY.type]: '要点：计算 QK^T / sqrt(d)、softmax 得权重、加权求和 V。',
  [SCENARIO.type]: '要点：长文本优先稀疏/线性注意力，结合显存预算做分块。'
}

// 会话状态：id -> { sessionType, courseTitle, status, startedAt, submittedAt, questions, answers }
const sessions = new Map()
let seq = 0

function nowIso() {
  return new Date().toISOString().replace('.000Z', 'Z')
}

function makeId(prefix) {
  seq += 1
  return `${prefix}-${String(seq).padStart(4, '0')}`
}

function questionFrom(template, videoId) {
  return { questionId: makeId('q'), videoId, ...template }
}

function buildPracticeQuestions() {
  return [
    questionFrom(INDEFINITE, VIDEOS[0].videoId),
    questionFrom(CODE, VIDEOS[1].videoId),
    questionFrom(ESSAY, VIDEOS[2].videoId)
  ]
}

function buildExamQuestions() {
  const list = []
  for (let i = 0; i < 20; i += 1) list.push(questionFrom(INDEFINITE, null))
  for (let i = 0; i < 5; i += 1) list.push(questionFrom(ESSAY, null))
  list.push(questionFrom(CODE, null))
  list.push(questionFrom(SCENARIO, null))
  return list
}

function ok(data) {
  return { code: 0, message: 'success', traceId: makeId('trace'), data }
}

function fail(code, message, data = null) {
  return { code, message, traceId: makeId('trace'), data }
}

function bodyOf(config) {
  if (typeof config.data === 'string') {
    try {
      return JSON.parse(config.data)
    } catch {
      return {}
    }
  }
  return config.data || {}
}

function pathOnly(config) {
  return (config.url || '').split('?')[0]
}

const detailPattern = /^\/api\/v1\/practice\/([^/]+)$/

export default [
  {
    method: 'GET',
    url: '/api/v1/practice/available-videos',
    handler: async () =>
      ok({ courseTitle: COURSE_TITLE, videos: VIDEOS.map((v) => ({ ...v })) })
  },
  {
    method: 'POST',
    url: '/api/v1/practice/start',
    handler: async (config) => {
      const { courseId, videoIds } = bodyOf(config)
      if (!courseId || !Array.isArray(videoIds) || videoIds.length === 0) {
        return fail(40000, '请至少选择一个已学完的视频')
      }
      const seconds = VIDEOS.filter((v) => videoIds.includes(v.videoId)).reduce(
        (sum, v) => sum + v.durationSeconds,
        0
      )
      if (seconds < 2700 || seconds > 7200) {
        return fail(40010, `所选视频累计时长 ${(seconds / 60).toFixed(1)} 分钟，需在 45–120 分钟之间`, {
          selectedMinutes: Number((seconds / 60).toFixed(1)),
          lowerMinutes: 45,
          upperMinutes: 120,
          diffMinutes: Number(Math.min(Math.abs(2700 - seconds), Math.abs(seconds - 7200)) / 60).toFixed(1)
        })
      }
      const practiceId = makeId('practice')
      sessions.set(practiceId, {
        sessionType: 'practice',
        courseTitle: COURSE_TITLE,
        status: 'in_progress',
        startedAt: nowIso(),
        submittedAt: null,
        questions: buildPracticeQuestions()
      })
      return ok({
        practiceId,
        sessionType: 'practice',
        totalDurationSeconds: seconds,
        questions: sessions.get(practiceId).questions.map((q) => ({ ...q })),
        warnings: []
      })
    }
  },
  {
    method: 'POST',
    url: '/api/v1/practice/chapter-exam',
    handler: async (config) => {
      const { courseId } = bodyOf(config)
      if (!courseId) return fail(40000, '缺少课程 ID')
      const practiceId = makeId('exam')
      sessions.set(practiceId, {
        sessionType: 'chapter_exam',
        courseTitle: COURSE_TITLE,
        status: 'in_progress',
        startedAt: nowIso(),
        submittedAt: null,
        questions: buildExamQuestions()
      })
      return ok({
        practiceId,
        sessionType: 'chapter_exam',
        totalDurationSeconds: 0,
        questions: sessions.get(practiceId).questions.map((q) => ({ ...q })),
        warnings: []
      })
    }
  },
  {
    method: 'POST',
    url: '/api/v1/practice/submit',
    handler: async (config) => {
      const { practiceId, answers } = bodyOf(config)
      const session = sessions.get(practiceId)
      if (!session) return fail(40400, '练习记录不存在')
      if (session.status === 'submitted') return fail(40900, '该练习已提交')
      const answerMap = new Map((answers || []).map((a) => [a.questionId, a.answer]))
      if (answerMap.size !== session.questions.length) {
        return fail(40000, '作答未覆盖全部题目')
      }

      let totalScore = 0
      let fullScore = 0
      let pendingReviewCount = 0
      const results = session.questions.map((q) => {
        const answer = answerMap.get(q.questionId)
        const full = 1
        // 主观题按 pending_review 演示 LLM 不可用降级（ACC-013）。
        // pending_review 题不计入 totalScore/fullScore，与后端 summarize_score 口径一致。
        if (q.type === 'essay' || q.type === 'scenario') {
          pendingReviewCount += 1
          return {
            ...q,
            answer,
            status: 'pending_review',
            isCorrect: null,
            score: null,
            fullScore: full,
            feedback: '待人工复核',
            referenceAnswer: REFERENCE[q.type],
            explanation: ''
          }
        }
        const ref = REFERENCE[q.type]
        const isCorrect = JSON.stringify(answer) === JSON.stringify(ref)
        const score = q.type === 'code' && Array.isArray(answer)
          ? Number((answer.filter((v, i) => v === ref[i]).length / ref.length).toFixed(2))
          : isCorrect ? 1 : 0
        totalScore += score
        fullScore += full // 仅 GRADED 题计入满分
        return {
          ...q,
          answer,
          status: 'graded',
          isCorrect,
          score,
          fullScore: full,
          feedback: isCorrect ? '正确。' : '答案与参考答案不符，请对照解析复习。',
          referenceAnswer: ref,
          explanation: '由知识点摘要生成，详见参考答案。'
        }
      })
      session.status = 'submitted'
      session.submittedAt = nowIso()
      session.answers = answers
      session.result = { totalScore, fullScore, pendingReviewCount, results }
      return ok({ practiceId, ...session.result })
    }
  },
  {
    method: 'GET',
    url: '/api/v1/practice/history',
    handler: async (config) => {
      const sessionType = new URLSearchParams((config.url || '').split('?')[1] || '').get('sessionType')
      if (sessionType && !['practice', 'chapter_exam'].includes(sessionType)) {
        return fail(40000, 'sessionType 非法')
      }
      const items = [...sessions.entries()]
        .filter(([, s]) => s.status === 'submitted' && (!sessionType || s.sessionType === sessionType))
        .map(([id, s]) => ({
          practiceId: id,
          sessionType: s.sessionType,
          courseTitle: s.courseTitle,
          startedAt: s.startedAt,
          submittedAt: s.submittedAt,
          totalScore: s.result.totalScore,
          fullScore: s.result.fullScore,
          status: 'submitted'
        }))
      return ok({ sessions: items })
    }
  },
  {
    // 放最后：精确路径（history 等）已在上面匹配，避免被此正则吞掉。
    method: 'GET',
    url: detailPattern,
    handler: async (config) => {
      const practiceId = pathOnly(config).match(detailPattern)?.[1] || ''
      const session = sessions.get(practiceId)
      if (!session || session.status !== 'submitted') return fail(40400, '记录不存在或未提交')
      return ok({
        practiceId,
        sessionType: session.sessionType,
        courseTitle: session.courseTitle,
        status: session.status,
        startedAt: session.startedAt,
        submittedAt: session.submittedAt,
        ...session.result
      })
    }
  }
]
