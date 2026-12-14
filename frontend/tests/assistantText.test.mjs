import assert from 'node:assert/strict'
import test from 'node:test'
import { renderAssistantText } from '../src/views/chat/components/assistantText.js'

test('保留代码缩进、双下划线与比较符', () => {
  const result = renderAssistantText('**示例**\n\n```py\nif a < b:\n    print(__name__)\n```')
  assert.match(result, /<strong>示例<\/strong>/)
  assert.match(result, /<pre><code[^>]*>if a &lt; b:\n {4}print\(__name__\)/)
})

test('支持课程比较表和行内代码', () => {
  const result = renderAssistantText('|方向|语言|\n|---|---|\n|后端|`Python`|')
  assert.match(result, /<table>/)
  assert.match(result, /<code>Python<\/code>/)
})

test('回复中的标签、图片、链接只展示文本', () => {
  const result = renderAssistantText('<img src=x onerror=alert(1)>\n![图片](https://example.org/i)\n[地址](https://example.org)\n<https://example.org>\n<script>alert(1)</script>')
  assert.doesNotMatch(result, /<(?:a|img|script)\b/i)
  assert.match(result, /&lt;img/)
})
