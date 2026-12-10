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
