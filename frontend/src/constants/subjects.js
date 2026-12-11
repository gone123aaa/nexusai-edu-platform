import { shallowRef } from 'vue'
import { getSubjectTree } from '@/api/sales'
import { generateCourseCoverDataUri } from '@/utils/courseCover'

// 分类树唯一来源是营销后端 GET /api/v1/sales/subjects（D-20，源自 data/seed/subjects.json）。
// 这里只保留空壳 ref，由 App.vue 顶层调用 loadSubjectTree() 统一加载、全应用共享；
// 前端不再硬编码维护分类树数据，VITE_USE_MOCK=true 时由 mock/sales.js 顶上。
export const subjectTree = shallowRef([])

let loadPromise = null
export function loadSubjectTree() {
  if (!loadPromise) {
    loadPromise = getSubjectTree()
      .then((res) => {
        subjectTree.value = Array.isArray(res?.data) ? res.data : []
      })
      .catch(() => {
        subjectTree.value = []
      })
      .finally(() => {
        // 允许后续重试（例如首次加载失败后重新进入应用）
        loadPromise = null
      })
  }
  return loadPromise
}

export function findSubjectMeta(parentId, childId) {
  const tree = subjectTree.value
  const parent = tree.find((subject) => subject.id === String(parentId || ''))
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

const BLOCKED_COVER_HOSTS = ['gjblog.oss-cn-shenzhen.aliyuncs.com']

/**
 * Resolve display cover URL for a course.
 * External mbz OSS covers enforce strict Referer hotlink protection (403 on localhost),
 * so each course receives a unique, chapter-titled editorial SVG cover.
 */
export function resolveCourseCover(course) {
  if (!course) return generateCourseCoverDataUri({})
  const raw = String(course.cover || '').trim()
  const isBlocked = BLOCKED_COVER_HOSTS.some((host) => raw.includes(host))
  if (raw && !isBlocked) return raw
  return generateCourseCoverDataUri(course)
}
