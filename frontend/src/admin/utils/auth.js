import Cookies from 'js-cookie'

// 后台管理端 JWT 独立 cookie，与前台学员 gj_token 隔离，避免互相覆盖。
const AdminTokenKey = 'admin_token'

export function getAdminToken() {
  return Cookies.get(AdminTokenKey)
}

export function setAdminToken(token) {
  return Cookies.set(AdminTokenKey, token, { expires: 1, path: '/' })
}

export function removeAdminToken() {
  return Cookies.remove(AdminTokenKey, { path: '/' })
}
