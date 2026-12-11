const TERMINAL_EVENT_NAMES = new Set(['done', 'error'])

/**
 * Incremental SSE frame parser for chat streams.
 *
 * Pure JavaScript (no Vue / DOM) so byte-splitting behaviour can be exercised
 * with plain Node during development. The caller feeds decoded text chunks and
 * receives typed events; the parser never throws.
 */
export function createSseParser() {
  let buffer = ''
  let pendingCR = false
  let terminal = false
  let firstChunk = true

  function feed(chunk) {
    if (terminal) return []
    let text = chunk == null ? '' : String(chunk)
    if (firstChunk) {
      firstChunk = false
      if (text.charCodeAt(0) === 0xfeff) text = text.slice(1)
    }
    if (pendingCR) {
      // A CRLF split across two reads is still exactly one line break.
      if (text.startsWith('\n')) text = text.slice(1)
      text = `\n${text}`
      pendingCR = false
    }
    if (text.endsWith('\r')) {
      pendingCR = true
      text = text.slice(0, -1)
    }
    buffer += text.replace(/\r\n/g, '\n').replace(/\r/g, '\n')
    return drain()
  }

  function end() {
    if (terminal) return []
    if (pendingCR) {
      buffer += '\n'
      pendingCR = false
    }
    const events = drain()
    if (terminal) return events
    terminal = true
    buffer = ''
    events.push({ type: 'truncated', message: '连接提前结束，回答未完成' })
    return events
  }

  function drain() {
    const events = []
    let boundary = buffer.indexOf('\n\n')
    while (boundary !== -1) {
      const frame = buffer.slice(0, boundary)
      buffer = buffer.slice(boundary + 2)
      events.push(...handleFrame(frame))
      if (terminal) {
        buffer = ''
        break
      }
      boundary = buffer.indexOf('\n\n')
    }
    return events
  }

  function handleFrame(frame) {
    if (!frame) return []
    let eventName = 'message'
    const dataLines = []
    for (const line of frame.split('\n')) {
      if (!line || line.startsWith(':')) continue
      const colon = line.indexOf(':')
      const field = colon === -1 ? line : line.slice(0, colon)
      let value = colon === -1 ? '' : line.slice(colon + 1)
      if (value.startsWith(' ')) value = value.slice(1)
      if (field === 'event') eventName = value
      else if (field === 'data') dataLines.push(value)
    }
    if (dataLines.length === 0) return []

    let payload
    try {
      payload = JSON.parse(dataLines.join('\n'))
    } catch {
      return [{ type: 'protocol', message: '事件数据不是合法 JSON' }]
    }

    if (eventName === 'delta') {
      const text = payload && typeof payload.text === 'string' ? payload.text : ''
      return text ? [{ type: 'delta', text }] : []
    }
    if (eventName === 'status') {
      const stage = payload && typeof payload.stage === 'string' ? payload.stage : ''
      const label = payload && typeof payload.label === 'string' ? payload.label : ''
      return stage || label ? [{ type: 'status', stage, label }] : []
    }
    if (TERMINAL_EVENT_NAMES.has(eventName)) {
      terminal = true
      return [{ type: eventName, data: payload }]
    }
    return []
  }

  return { feed, end }
}
