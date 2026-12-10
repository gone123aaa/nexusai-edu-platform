export function parseTime(time, cFormat) {
  if (!time && time !== 0) {
    return null
  }
  const format = cFormat || '{y}-{m}-{d} {h}:{i}:{s}'
  let date
  if (typeof time === 'object') {
    date = time
  } else {
    let val = time
    if (typeof val === 'string') {
      if (/^[0-9]+$/.test(val)) {
        val = parseInt(val, 10)
      } else {
        val = val.replace(/-/g, '/')
      }
    }
    if (typeof val === 'number' && val.toString().length === 10) {
      val = val * 1000
    }
    date = new Date(val)
  }
  const formatObj = {
    y: date.getFullYear(),
    m: date.getMonth() + 1,
    d: date.getDate(),
    h: date.getHours(),
    i: date.getMinutes(),
    s: date.getSeconds(),
    a: date.getDay()
  }
  return format.replace(/{([ymdhisa])+}/g, (_result, key) => {
    const value = formatObj[key]
    if (key === 'a') {
      return ['日', '一', '二', '三', '四', '五', '六'][value]
    }
    return value.toString().padStart(2, '0')
  })
}
