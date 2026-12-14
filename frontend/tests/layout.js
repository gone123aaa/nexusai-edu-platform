// 在 VITE_USE_MOCK=true 的开发服务器上访问 /tests/layout.html。使用无登录态窗口。
const frame = document.querySelector('iframe')
const results = document.querySelector('#results')
const page = () => frame.contentDocument
const waitFrame = () => new Promise(resolve => requestAnimationFrame(resolve))

async function until(read) {
  const end = performance.now() + 10000
  while (!read()) {
    if (performance.now() > end) throw new Error('等待超时 ' + read)
    await waitFrame()
  }
  return read()
}

async function resize(width, height) {
  frame.width = width
  frame.height = height
  await waitFrame()
  await waitFrame()
}

async function open(path, selector) {
  frame.src = path
  await until(() => page()?.querySelector(selector))
  await waitFrame()
  await until(() => !page().getAnimations().some(a => a.effect.getTiming().iterations !== Infinity))
}

function check(condition, title) {
  results.textContent += (condition ? 'PASS ' : 'FAIL ') + frame.width + '×' + frame.height + ' ' + title + '\n'
}

async function run() {
  if (import.meta.env.VITE_USE_MOCK !== 'true') throw new Error('请启用 VITE_USE_MOCK=true')
  await resize(1024, 768)
  await open('/#/', '#hero-title')
  const fab = page().querySelector('.sales-fab')
  check(fab.innerText.includes('AI'), '首屏可识别 AI 入口')
  fab.click()
  await until(() => page().querySelector('textarea'))
  await until(() => !page().getAnimations().some(a => a.effect.getTiming().iterations !== Infinity))
  const dialog = page().querySelector('[role="dialog"]')
  for (const size of [[1366, 650], [1024, 768], [390, 844], [320, 568], [844, 390], [568, 320]]) {
    await resize(...size)
    const suggestions = dialog.querySelectorAll('.starters button')
    check(suggestions.length === 3 && suggestions[2].getBoundingClientRect().bottom <= dialog.querySelector('.composer').getBoundingClientRect().top,
      '三个示例均可直接看到')
    const box = dialog.getBoundingClientRect()
    const send = dialog.querySelector('.action-button').getBoundingClientRect()
    check(box.left >= 0 && box.right <= size[0] && send.bottom <= size[1] && send.right <= size[0],
      '选课对话和发送按钮在视口内')
  }
  await resize(390, 844)
  const prompt = page().querySelector('.sales-chat button:not([disabled])')
  const question = prompt?.textContent.trim()
  if (prompt) prompt.click()
  await waitFrame()
  check(prompt && page().querySelector('textarea').value === question && !page().querySelector('[role="log"] article'), '示例问题只填入草稿')
  check(page().activeElement === dialog.querySelector('textarea'), '示例选中后可以直接编辑')
  dialog.querySelector('.action-button').focus()
  const tab = new frame.contentWindow.KeyboardEvent('keydown', { key: 'Tab', bubbles: true, cancelable: true })
  dialog.querySelector('.action-button').dispatchEvent(tab)
  check(tab.defaultPrevented && page().activeElement === dialog.querySelector('.sales-close-btn'), 'Tab 从末尾返回对话框首项')
  const input = dialog.querySelector('textarea')
  input.focus()
  input.dispatchEvent(new frame.contentWindow.KeyboardEvent('keydown', { key: 'Enter', isComposing: true, bubbles: true }))
  await waitFrame()
  check(input.value === question && page().activeElement === input, '中文输入法确认不会发送消息')
  const root = page().documentElement
  root.style.setProperty('--visible-height', '356px')
  root.style.setProperty('--visible-top', '16px')
  await waitFrame()
  check(dialog.getBoundingClientRect().top === 16 && dialog.querySelector('.action-button').getBoundingClientRect().bottom <= 372, '键盘压缩可见区域后仍可发送')
  root.style.removeProperty('--visible-height')
  root.style.removeProperty('--visible-top')
  page().querySelector('.sales-close-btn').click()
  await until(() => fab.offsetWidth > 0)
  await waitFrame()
  check(page().activeElement === fab, '关闭后焦点回到入口')
  await until(() => page().querySelectorAll('#directions a span').length === 4)
  for (const size of [[1440, 900], [1366, 650], [1093, 500], [1024, 768], [801, 540], [800, 520], [844, 390], [667, 375], [568, 320], [390, 844], [375, 667], [320, 568]]) {
    await resize(...size)
    const bounds = selector => page().querySelector(selector).getBoundingClientRect()
    const arrow = bounds('.scroll-services')
    const hero = bounds('.hero-actions')
    const launch = fab.getBoundingClientRect()
    check(arrow.bottom <= size[1] && hero.top > bounds('.hero-copy').bottom &&
      hero.bottom < launch.top && arrow.right < launch.left, '首屏操作可见且互不遮挡')
    const items = [...page().querySelectorAll('#directions a span')].map(el => el.getBoundingClientRect().y)
    check(items[0] === items[1] && items[2] === items[3] &&
      (size[0] <= 800 || items[0] === items[3]), '同排课程入口对齐')
  }

  await resize(375, 667)
  await open('/#/login', 'input[type="password"]')
  for (const size of [[320, 568], [375, 667], [390, 844], [844, 390], [667, 375], [568, 320], [1093, 500]]) {
    await resize(...size)
    const button = page().querySelector('form button[type="submit"]') || page().querySelector('form button')
    check(button.getBoundingClientRect().bottom <= size[1], '学员登录按钮完整显示')
  }

  await open('/#/chat', '.chat-stage')
  for (const size of [[1280, 560], [780, 600], [390, 844], [844, 390], [568, 320]]) {
    await resize(...size)
    const send = await until(() => page().querySelector('.action-button'))
    check(send.getBoundingClientRect().bottom <= size[1], '助教发送按钮完整显示')
  }

  await resize(390, 844)
  await open('/admin.html#/login', '.admin-login')
  for (const size of [[390, 844], [375, 667], [844, 390], [1366, 650]]) {
    await resize(...size)
    const doc = page().documentElement
    check(doc.scrollWidth === doc.clientWidth && doc.scrollHeight === doc.clientHeight, '后台登录无溢出')
  }
}

run().then(() => { results.textContent += '检查结束' }).catch(error => { results.textContent += 'ERROR ' + error })
