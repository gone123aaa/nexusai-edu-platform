// SSE 解析器长期回归测试（零依赖，用 Node 内置 test runner）。
// 运行：node --test frontend/tests/sseParser.test.mjs
import assert from 'node:assert/strict'
import test from 'node:test'

import { createSseParser } from '../src/views/chat/components/sseParser.js'

function collect(chunks) {
  const parser = createSseParser()
  const events = []
  for (const chunk of chunks) events.push(...parser.feed(chunk))
  events.push(...parser.end())
  return events
}

test('一次读取包含多个完整事件', () => {
  const stream =
    'event: delta\ndata: {"text":"你"}\n\nevent: delta\ndata: {"text":"好"}\n\n' +
    'event: done\ndata: {"messageId":"m1","sources":[]}\n\n'

  assert.deepEqual(collect([stream]), [
    { type: 'delta', text: '你' },
    { type: 'delta', text: '好' },
    { type: 'done', data: { messageId: 'm1', sources: [] } }
  ])
})

test('任意字符边界切开也能还原', () => {
  const stream =
    'event: delta\ndata: {"text":"你"}\n\nevent: delta\ndata: {"text":"好"}\n\n' +
    'event: done\ndata: {"messageId":"m1","sources":[]}\n\n'

  assert.equal(collect([...stream]).length, 3)
})

test('CRLF 跨读取', () => {
  const stream = 'event: delta\r\ndata: {"text":"A"}\r\n\r\nevent: done\r\ndata: {}\r\n\r\n'
  const chunks = []
  for (let i = 0; i < stream.length; i += 3) chunks.push(stream.slice(i, i + 3))

  const events = collect(chunks)

  assert.deepEqual(events[0], { type: 'delta', text: 'A' })
  assert.equal(events[1].type, 'done')
})

test('中文多字节被字节级切开', () => {
  const bytes = new TextEncoder().encode(
    'event: delta\ndata: {"text":"多头注意力"}\n\nevent: done\ndata: {}\n\n'
  )
  const decoder = new TextDecoder('utf-8')
  const parser = createSseParser()
  const events = []
  for (let i = 0; i < bytes.length; i += 2) {
    events.push(...parser.feed(decoder.decode(bytes.slice(i, i + 2), { stream: true })))
  }
  events.push(...parser.feed(decoder.decode()))
  events.push(...parser.end())

  assert.equal(events[0].text, '多头注意力')
})

test('注释 / id / retry / 未知事件被忽略', () => {
  const stream =
    ': ping\nid: 1\nretry: 100\nevent: delta\ndata: {"text":"X"}\n\n' +
    'event: something\ndata: {"a":1}\n\nevent: done\ndata: {}\n\n'

  assert.deepEqual(collect([stream]), [
    { type: 'delta', text: 'X' },
    { type: 'done', data: {} }
  ])
})

test('多行 data 按 SSE 规范拼接', () => {
  const stream = 'event: done\ndata: {"messageId":"m",\ndata: "sources":[]}\n\n'

  assert.deepEqual(collect([stream]), [{ type: 'done', data: { messageId: 'm', sources: [] } }])
})

test('未收到终止事件即 EOF 时报告截断', () => {
  const events = collect(['event: delta\ndata: {"text":"A"}\n\n'])

  assert.deepEqual(
    events.map((event) => event.type),
    ['delta', 'truncated']
  )
})

test('非法 JSON 报告 protocol 错误', () => {
  const events = collect(['event: delta\ndata: {bad}\n\n'])

  assert.equal(events[0].type, 'protocol')
})

test('终止事件后不再解析后续帧', () => {
  const stream =
    'event: error\ndata: {"code":50001,"message":"x"}\n\n' +
    'event: delta\ndata: {"text":"late"}\n\n'

  assert.deepEqual(
    collect([stream]).map((event) => event.type),
    ['error']
  )
})
