// 学情看板 Mock（Fake 联调口径）。
// 数据结构严格对齐 docs/contracts/api/analytics.md：camelCase、比率 0–1、时间为 UTC ISO。
// 接口就绪后关闭 VITE_USE_MOCK 即可切换到真实后端。
const OVERVIEW = {
  profile: {
    purchasedCourseCount: 2,
    completedVideoCount: 9,
    totalVideoCount: 14,
    overallAccuracy: 0.6667,
    subjectiveAverageScore: 0.75,
    lastActiveAt: '2026-12-10T03:20:00+00:00'
  },
  masteryTrend: [
    {
      courseId: '1947866074820304898',
      courseTitle: '第五模块：Transformer 热身赛',
      date: '2026-12-05',
      accuracy: 0.5,
      gradedAnswerCount: 4
    },
    {
      courseId: '1947866074820304898',
      courseTitle: '第五模块：Transformer 热身赛',
      date: '2026-12-06',
      accuracy: 0.6667,
      gradedAnswerCount: 6
    },
    {
      courseId: '1947866074820304898',
      courseTitle: '第五模块：Transformer 热身赛',
      date: '2026-12-09',
      accuracy: 0.8,
      gradedAnswerCount: 5
    },
    {
      courseId: '1947866074820304898',
      courseTitle: '第五模块：Transformer 热身赛',
      date: '2026-12-10',
      accuracy: 0.75,
      gradedAnswerCount: 4
    },
    {
      courseId: '1947866074820305123',
      courseTitle: '第三模块：神经网络基础',
      date: '2026-12-05',
      accuracy: 0.4,
      gradedAnswerCount: 5
    },
    {
      courseId: '1947866074820305123',
      courseTitle: '第三模块：神经网络基础',
      date: '2026-12-07',
      accuracy: 0.5,
      gradedAnswerCount: 6
    },
    {
      courseId: '1947866074820305123',
      courseTitle: '第三模块：神经网络基础',
      date: '2026-12-10',
      accuracy: 0.4286,
      gradedAnswerCount: 7
    }
  ],
  weakPoints: [
    {
      courseId: '1947866074820305123',
      courseTitle: '第三模块：神经网络基础',
      accuracy: 0.4286,
      attribution:
        '课程「第三模块：神经网络基础」正确率为 42.9%，建议回看反向传播与梯度下降相关视频，并针对错题知识点加强练习。'
    }
  ]
}

const studentPattern = /^\/api\/v1\/analytics\/student\/[^/]+$/

export default [
  {
    method: 'GET',
    url: studentPattern,
    handler: async () => ({ code: 0, message: 'success', data: OVERVIEW })
  }
]
