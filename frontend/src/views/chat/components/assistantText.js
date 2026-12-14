import MarkdownIt from 'markdown-it'

// 仅供回复正文使用。禁止原始 HTML、自动链接和远程图片，引用仍走独立的来源按钮。
const markdown = new MarkdownIt({ html: false, breaks: true, linkify: false })
  .disable(['link', 'image', 'autolink', 'reference'])

export function renderAssistantText(text) {
  return markdown.render(text || '')
}
