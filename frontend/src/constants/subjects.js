export const SUBJECT_TREE = [
  {
    id: '1934275035996008450',
    title: '人工智能',
    description: '聚焦大模型应用、算法研发与算力架构，构建 AI 工程实战能力。',
    icon: 'Cpu',
    children: [
      { id: '2114657204919508994', title: '大模型应用开发岗' },
      { id: '2114657205011783682', title: '大模型算法开发岗' },
      { id: '2114657479080189954', title: '大模型公共知识' }
    ]
  },
  {
    id: '1934275036142809090',
    title: '前端开发',
    description: '夯实现代 Web 交互与脚本核心，从基础语法到工程化落地。',
    icon: 'Monitor',
    children: [
      { id: '1934275036176363522', title: 'JavaScript' },
      { id: '1934275036218306561', title: 'jquery' }
    ]
  },
  {
    id: '1934275036251860994',
    title: '后端开发',
    description: '覆盖 Java 核心、企业级框架、系统架构与全链路实战项目。',
    icon: 'Connection',
    children: [
      { id: '1934275036285415426', title: 'Java基础' },
      { id: '1934275036327358466', title: 'JavaEE' },
      { id: '1934275036365107201', title: '框架技术' },
      { id: '1934275036407050241', title: '操作系统与架构设计' },
      { id: '1934275036448993282', title: '实战项目' }
    ]
  },
  {
    id: '1934275036495130625',
    title: '数据库开发',
    description: '深入关系型数据库设计、SQL 调优与 JDBC 数据访问实践。',
    icon: 'Coin',
    children: [
      { id: '1934275036528685058', title: '数据库与JDBC' }
    ]
  }
]

export function findSubjectMeta(parentId, childId) {
  const parent = SUBJECT_TREE.find((subject) => subject.id === String(parentId || ''))
  const child = parent && parent.children.find((subject) => subject.id === String(childId || ''))
  return {
    parentTitle: parent ? parent.title : '',
    childTitle: child ? child.title : ''
  }
}

export function formatDurationMinutes(seconds) {
  return seconds > 0 ? Math.max(1, Math.round(Number(seconds) / 60)) : 0
}

const HTML_ENTITIES = {
  '&nbsp;': ' ',
  '&ldquo;': '“',
  '&rdquo;': '”',
  '&amp;': '&',
  '&lt;': '<',
  '&gt;': '>',
  '&quot;': '"',
  '&#39;': "'"
}

export function stripHtml(html) {
  return String(html == null ? '' : html)
    .replace(/<!--[\s\S]*?-->|<\/?[a-z](?:[^<>"']|"[^"]*"|'[^']*')*>/gi, ' ')
    .replace(/&(?:nbsp|ldquo|rdquo|amp|lt|gt|quot|#39);/g, (entity) => HTML_ENTITIES[entity])
    .replace(/\s+/g, ' ')
    .trim()
}
