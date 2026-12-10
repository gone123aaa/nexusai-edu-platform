const getters = {
  sidebar: state => state.app.sidebar,
  device: state => state.app.device,
  token: state => state.user.token,
  userInfo: state => state.user.userInfo,
  isLoggedIn: state => Boolean(state.user.token && state.user.userInfo),
  name: state => (state.user.userInfo && (state.user.userInfo.nickname || state.user.userInfo.mobile)) || '',
  avatar: state => (state.user.userInfo && state.user.userInfo.avatar) || ''
}
export default getters
