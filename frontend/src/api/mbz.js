import request from '@/utils/request/mbz'

export function login(data) {
  return request({ url: '/educenter/member/login', method: 'post', data })
}

export function checkLoginCredentials(silent = true) {
  return request({ url: '/educenter/member/loginCredentials', method: 'get', silent })
}

export function getMemberInfo(silent = false) {
  return request({ url: '/educenter/member/getMemberInfo', method: 'get', silent })
}

export function getFrontCourseList(page = 1, limit = 12, data = {}) {
  return request({
    url: `/eduservice/coursefront/getFrontCourseList/${page}/${limit}/undefined`,
    method: 'post',
    data
  })
}

export function getUsersCourseList(page = 1, limit = 8, data = {}) {
  return request({
    url: `/eduservice/coursefront/getUsersCourseList/${page}/${limit}`,
    method: 'post',
    data
  })
}

function parseWithLargeIntStrings(raw) {
  if (typeof raw !== 'string') return raw
  try {
    const safe = raw.replace(/("(?:id|courseId|chapterId)"\s*:\s*)(\d{16,})/g, '$1"$2"')
    return JSON.parse(safe)
  } catch {
    return raw
  }
}

export function getFrontVideoList(courseId, page = 1, limit = 100, data = {}) {
  return request({
    url: `/eduvod/video/getFrontVideoList/${encodeURIComponent(String(courseId))}/${page}/${limit}`,
    method: 'post',
    data,
    transformResponse: [parseWithLargeIntStrings]
  })
}

export function getPlayAuth(videoSourceId) {
  return request({
    url: `/eduvod/video/getPlayAuth/${encodeURIComponent(String(videoSourceId))}`,
    method: 'get',
    silent: true
  })
}
