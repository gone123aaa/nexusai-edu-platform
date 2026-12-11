import { ref } from 'vue'

import { createSseParser } from './sseParser'

function resolveHeaders(headers) {
  if (typeof headers === 'function') return headers() || {}
  return headers || {}
}

async function readHttpError(response) {
  let payload = null
  try {
    payload = await response.json()
  } catch {
    payload = null
  }
  return {
    kind: 'http',
    status: response.status,
    code: payload && typeof payload.code === 'number' ? payload.code : undefined,
    message:
      payload && typeof payload.message === 'string'
        ? payload.message
        : `请求失败（HTTP ${response.status}）`,
    traceId: payload && typeof payload.traceId === 'string' ? payload.traceId : undefined
  }
}

/**
 * Transport layer for chat SSE streams.
 *
 * Sales is a guest API (no token); teaching passes `headers` returning the
 * X-Mbz-Token header. This composable never redirects or shows toasts: the page
 * decides how to react to `onError` (e.g. code 40101 -> login).
 */
export function useChatStream(options = {}) {
  const streaming = ref(false)
  let controller = null
  let externalSignal = null
  let externalAbortHandler = null

  function detachExternalSignal() {
    if (externalSignal && externalAbortHandler) {
      externalSignal.removeEventListener('abort', externalAbortHandler)
    }
    externalAbortHandler = null
  }

  function abort() {
    if (controller) controller.abort()
    detachExternalSignal()
  }

  function notifyError(error) {
    if (typeof options.onError === 'function') options.onError(error)
  }

  function dispatch(events) {
    for (const event of events) {
      if (event.type === 'delta') {
        if (typeof options.onDelta === 'function') options.onDelta(event.text)
      } else if (event.type === 'status') {
        if (typeof options.onStatus === 'function') options.onStatus(event)
      } else if (event.type === 'done') {
        if (typeof options.onDone === 'function') options.onDone(event.data)
        return true
      } else if (event.type === 'error') {
        const data = event.data || {}
        notifyError({
          kind: 'event',
          code: typeof data.code === 'number' ? data.code : undefined,
          message: typeof data.message === 'string' ? data.message : '服务返回错误',
          traceId: typeof data.traceId === 'string' ? data.traceId : undefined
        })
        return true
      } else if (event.type === 'truncated') {
        notifyError({ kind: 'truncated', message: event.message })
        return true
      } else if (event.type === 'protocol') {
        notifyError({ kind: 'protocol', message: event.message })
        return true
      }
    }
    return false
  }

  async function consume(response, ctrl) {
    if (!response.body) {
      notifyError({ kind: 'network', message: '当前浏览器不支持流式响应' })
      return
    }
    const reader = response.body.getReader()
    const decoder = new TextDecoder('utf-8')
    const parser = createSseParser()
    try {
      while (!ctrl.signal.aborted) {
        const { done, value } = await reader.read()
        if (done) break
        if (dispatch(parser.feed(decoder.decode(value, { stream: true })))) {
          await reader.cancel().catch(() => {})
          return
        }
      }
      if (ctrl.signal.aborted) return
      const tail = decoder.decode()
      dispatch([...parser.feed(tail), ...parser.end()])
    } finally {
      reader.releaseLock()
    }
  }

  async function start(payload = {}) {
    if (streaming.value) abort()
    const ctrl = new AbortController()
    controller = ctrl

    externalSignal = options.signal || null
    if (externalSignal) {
      if (externalSignal.aborted) ctrl.abort()
      else {
        externalAbortHandler = () => ctrl.abort()
        externalSignal.addEventListener('abort', externalAbortHandler, { once: true })
      }
    }

    streaming.value = true
    try {
      const response = await fetch(options.url, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
          ...resolveHeaders(options.headers)
        },
        body: JSON.stringify(payload),
        signal: ctrl.signal,
        credentials: 'same-origin'
      })
      const contentType = response.headers.get('content-type') || ''
      if (!response.ok || !contentType.includes('text/event-stream')) {
        notifyError(await readHttpError(response))
        return
      }
      await consume(response, ctrl)
    } catch {
      if (ctrl.signal.aborted) notifyError({ kind: 'aborted', message: '已取消' })
      else notifyError({ kind: 'network', message: '网络异常，请稍后重试' })
    } finally {
      streaming.value = false
      detachExternalSignal()
      controller = null
      externalSignal = null
      if (typeof options.onFinally === 'function') options.onFinally()
    }
  }

  return { start, abort, streaming }
}
