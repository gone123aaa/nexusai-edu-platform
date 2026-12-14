// 站内视频播放进度（断点续播）与弹幕 API 封装。
// 鉴权头 X-Mbz-Token 由 request 拦截器统一注入。
import request from '@/utils/request/api'

export function getCourseProgress(courseId) {
  return request({
    url: '/video/progress',
    method: 'get',
    params: { courseId },
    silent: true
  })
}

export function saveVideoProgress({
  courseId,
  videoId,
  positionSeconds,
  durationSeconds,
  completed = false
}) {
  return request({
    url: '/video/progress',
    method: 'put',
    data: {
      courseId: String(courseId),
      videoId: String(videoId),
      positionSeconds: Number(positionSeconds) || 0,
      durationSeconds: Number(durationSeconds) || 0,
      completed: Boolean(completed)
    },
    silent: true
  })
}

export function getVideoDanmaku(videoId) {
  return request({
    url: '/video/danmaku',
    method: 'get',
    params: { videoId },
    silent: true
  })
}

export function sendVideoDanmaku({ courseId, videoId, content, timeSeconds, color, mode }) {
  return request({
    url: '/video/danmaku',
    method: 'post',
    data: {
      courseId: String(courseId),
      videoId: String(videoId),
      content,
      timeSeconds: Number(timeSeconds) || 0,
      color,
      mode
    },
    silent: true
  })
}

export function reportStudyHeartbeat({ courseId, videoId, seconds }) {
  return request({
    url: '/analytics/study-time/heartbeat',
    method: 'post',
    data: {
      courseId: String(courseId),
      videoId: String(videoId),
      seconds: Math.round(Number(seconds) || 0)
    },
    silent: true
  })
}

export function getStudySummary() {
  return request({
    url: '/analytics/study-summary',
    method: 'get',
    silent: true
  })
}
