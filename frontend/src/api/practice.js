// 自主练习 / 章节考试 API 封装（docs/contracts/api/practice.md）。
// 鉴权头 X-Mbz-Token 由 request 拦截器统一注入，前端不传 studentId（D-07）。
// silent: true 由页面自行处理业务错误码（40010 时长 / 42900 限额等）。
import request from '@/utils/request/api'

export function getAvailableVideos(courseId) {
  return request({
    url: '/practice/available-videos',
    method: 'get',
    params: { courseId },
    silent: true
  })
}

export function startPractice(courseId, videoIds) {
  return request({
    url: '/practice/start',
    method: 'post',
    data: { courseId, videoIds },
    timeout: 150000,
    silent: true
  })
}

export function startChapterExam(courseId, chapterId) {
  return request({
    url: '/practice/chapter-exam',
    method: 'post',
    data: { courseId, chapterId },
    timeout: 150000,
    silent: true
  })
}

export function submitPractice(practiceId, answers) {
  return request({
    url: '/practice/submit',
    method: 'post',
    data: { practiceId, answers },
    timeout: 90000,
    silent: true
  })
}

export function getPracticeHistory(sessionType) {
  return request({
    url: '/practice/history',
    method: 'get',
    params: sessionType ? { sessionType } : {},
    silent: true
  })
}

export function getPracticeDetail(practiceId) {
  return request({
    url: `/practice/${practiceId}`,
    method: 'get',
    silent: true
  })
}
