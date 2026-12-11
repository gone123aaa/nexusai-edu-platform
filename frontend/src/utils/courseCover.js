/**
 * Deterministic per-course editorial SVG cover generator.
 * Each course gets a unique visual style (palette + geometric motif) and renders
 * its chapter/module badge and title crisply at any resolution.
 */

const PALETTES = [
  {
    bg1: '#0F1116',
    bg2: '#1C222D',
    ink: '#F8FAFC',
    muted: '#9AA4B2',
    accent: '#4CC3C8',
    badgeBg: 'rgba(76, 195, 200, 0.14)',
    badgeText: '#7FE0E4',
    line: 'rgba(255, 255, 255, 0.12)',
    glow: 'rgba(76, 195, 200, 0.18)'
  },
  {
    bg1: '#F7F8FA',
    bg2: '#E9EDF3',
    ink: '#111317',
    muted: '#646B76',
    accent: '#1E5A63',
    badgeBg: 'rgba(30, 90, 99, 0.10)',
    badgeText: '#174951',
    line: 'rgba(17, 19, 23, 0.10)',
    glow: 'rgba(30, 90, 99, 0.10)'
  },
  {
    bg1: '#102229',
    bg2: '#1A3A44',
    ink: '#F5FAFB',
    muted: '#97B8C1',
    accent: '#6FD3D8',
    badgeBg: 'rgba(111, 211, 216, 0.15)',
    badgeText: '#9EE8EC',
    line: 'rgba(255, 255, 255, 0.13)',
    glow: 'rgba(111, 211, 216, 0.16)'
  },
  {
    bg1: '#F4F2ED',
    bg2: '#E6E2D9',
    ink: '#191816',
    muted: '#66615A',
    accent: '#9C5638',
    badgeBg: 'rgba(156, 86, 56, 0.11)',
    badgeText: '#84462B',
    line: 'rgba(25, 24, 22, 0.10)',
    glow: 'rgba(156, 86, 56, 0.10)'
  },
  {
    bg1: '#131729',
    bg2: '#202744',
    ink: '#F7F8FC',
    muted: '#9EA6C4',
    accent: '#8EA4F8',
    badgeBg: 'rgba(142, 164, 248, 0.16)',
    badgeText: '#BAC9FF',
    line: 'rgba(255, 255, 255, 0.12)',
    glow: 'rgba(142, 164, 248, 0.16)'
  },
  {
    bg1: '#EEF2F7',
    bg2: '#DFE6F0',
    ink: '#0F172A',
    muted: '#5B677B',
    accent: '#2B5B84',
    badgeBg: 'rgba(43, 91, 132, 0.11)',
    badgeText: '#1E4668',
    line: 'rgba(15, 23, 42, 0.10)',
    glow: 'rgba(43, 91, 132, 0.11)'
  },
  {
    bg1: '#191716',
    bg2: '#2A2623',
    ink: '#FAF8F5',
    muted: '#ADA59B',
    accent: '#DFA45A',
    badgeBg: 'rgba(223, 164, 90, 0.15)',
    badgeText: '#F0C284',
    line: 'rgba(255, 255, 255, 0.12)',
    glow: 'rgba(223, 164, 90, 0.15)'
  },
  {
    bg1: '#EDF3F1',
    bg2: '#DDE8E4',
    ink: '#12211E',
    muted: '#586E68',
    accent: '#23665D',
    badgeBg: 'rgba(35, 102, 93, 0.11)',
    badgeText: '#1A524A',
    line: 'rgba(18, 33, 30, 0.10)',
    glow: 'rgba(35, 102, 93, 0.11)'
  }
]

const coverCache = new Map()

function hashString(input) {
  let hash = 2166136261
  const text = String(input || '')
  for (let i = 0; i < text.length; i += 1) {
    hash ^= text.charCodeAt(i)
    hash = Math.imul(hash, 16777619)
  }
  return hash >>> 0
}

function escapeXml(value) {
  return String(value || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function visualLength(str) {
  let len = 0
  for (const ch of str) {
    len += ch.charCodeAt(0) > 255 ? 2 : 1.08
  }
  return len
}

function wrapTitle(text, maxUnits = 20, maxLines = 2) {
  const clean = String(text || '').trim()
  if (!clean) return ['系统进阶课程']
  const lines = []
  let current = ''
  let units = 0
  for (const ch of clean) {
    const chUnits = ch.charCodeAt(0) > 255 ? 2 : 1.08
    if (units + chUnits > maxUnits && current) {
      lines.push(current.trim())
      if (lines.length === maxLines) {
        const last = lines[maxLines - 1]
        lines[maxLines - 1] = last.length > 1 ? `${last.slice(0, -1)}…` : `${last}…`
        return lines
      }
      current = ch
      units = chUnits
    } else {
      current += ch
      units += chUnits
    }
  }
  if (current) lines.push(current.trim())
  return lines
}

function splitCourseTitle(title, fallbackBadge) {
  const raw = String(title || '').trim()
  if (!raw) return { badge: fallbackBadge || '精选课程', heading: '系统进阶课程' }

  const colonMatch = raw.match(/^([^：:]{2,14})[：:]\s*(.+)$/)
  if (colonMatch) {
    return { badge: colonMatch[1].trim(), heading: colonMatch[2].trim() }
  }

  const partMatch = raw.match(/^(.+?)\s+(第[一二三四五六七八九十百0-9]+[部分章讲节模块])$/)
  if (partMatch) {
    return { badge: partMatch[2].trim(), heading: partMatch[1].trim() }
  }

  return { badge: fallbackBadge || '系统课程', heading: raw }
}

function renderMotif(motifIndex, palette) {
  const { line, accent, glow } = palette
  switch (motifIndex) {
    case 0:
      return `
        <circle cx="670" cy="225" r="165" fill="none" stroke="${line}" stroke-width="1.2"/>
        <circle cx="670" cy="225" r="115" fill="none" stroke="${line}" stroke-width="1.2" stroke-dasharray="6 6"/>
        <circle cx="670" cy="225" r="62" fill="${glow}" stroke="${accent}" stroke-width="1.4"/>
        <line x1="500" y1="225" x2="800" y2="225" stroke="${line}" stroke-width="1"/>
        <line x1="670" y1="40" x2="670" y2="410" stroke="${line}" stroke-width="1"/>
        <circle cx="785" cy="225" r="5" fill="${accent}"/>
      `
    case 1:
      return `
        <g opacity="0.95">
          <rect x="540" y="92" width="180" height="16" rx="8" fill="${line}"/>
          <rect x="580" y="132" width="170" height="16" rx="8" fill="${glow}" stroke="${accent}" stroke-width="1"/>
          <rect x="520" y="172" width="210" height="16" rx="8" fill="${line}"/>
          <rect x="565" y="212" width="185" height="16" rx="8" fill="${line}"/>
          <rect x="535" y="252" width="150" height="16" rx="8" fill="${accent}" opacity="0.72"/>
          <rect x="590" y="292" width="160" height="16" rx="8" fill="${line}"/>
          <rect x="550" y="332" width="120" height="16" rx="8" fill="${line}"/>
        </g>
      `
    case 2:
      return `
        <g stroke="${line}" stroke-width="1.2" fill="none">
          <line x1="540" y1="120" x2="650" y2="95"/>
          <line x1="650" y1="95" x2="740" y2="175"/>
          <line x1="540" y1="120" x2="610" y2="230"/>
          <line x1="610" y1="230" x2="740" y2="175"/>
          <line x1="610" y1="230" x2="725" y2="315"/>
          <line x1="530" y1="330" x2="610" y2="230"/>
          <line x1="530" y1="330" x2="725" y2="315"/>
        </g>
        <circle cx="540" cy="120" r="6" fill="${line}"/>
        <circle cx="650" cy="95" r="8" fill="${accent}"/>
        <circle cx="740" cy="175" r="6" fill="${line}"/>
        <circle cx="610" cy="230" r="14" fill="${glow}" stroke="${accent}" stroke-width="1.6"/>
        <circle cx="725" cy="315" r="7" fill="${accent}" opacity="0.8"/>
        <circle cx="530" cy="330" r="5" fill="${line}"/>
      `
    case 3:
      return `
        <g transform="translate(525, 90)">
          <polygon points="120,20 230,78 120,136 10,78" fill="${glow}" stroke="${accent}" stroke-width="1.4"/>
          <polygon points="120,90 230,148 120,206 10,148" fill="none" stroke="${line}" stroke-width="1.3"/>
          <polygon points="120,160 230,218 120,276 10,218" fill="none" stroke="${line}" stroke-width="1.3"/>
        </g>
      `
    case 4:
      return `
        <g transform="translate(540, 88)">
          <rect x="0" y="0" width="54" height="54" rx="8" fill="none" stroke="${line}" stroke-width="1.2"/>
          <rect x="68" y="0" width="54" height="54" rx="8" fill="${glow}" stroke="${accent}" stroke-width="1.4"/>
          <rect x="136" y="0" width="54" height="54" rx="8" fill="none" stroke="${line}" stroke-width="1.2"/>
          <rect x="0" y="68" width="54" height="54" rx="8" fill="${line}"/>
          <rect x="68" y="68" width="54" height="54" rx="8" fill="none" stroke="${line}" stroke-width="1.2"/>
          <rect x="136" y="68" width="54" height="54" rx="8" fill="${accent}" opacity="0.78"/>
          <rect x="0" y="136" width="54" height="54" rx="8" fill="none" stroke="${line}" stroke-width="1.2"/>
          <rect x="68" y="136" width="54" height="54" rx="8" fill="${glow}" stroke="${accent}" stroke-width="1.2"/>
          <rect x="136" y="136" width="54" height="54" rx="8" fill="none" stroke="${line}" stroke-width="1.2"/>
          <rect x="0" y="204" width="54" height="54" rx="8" fill="none" stroke="${line}" stroke-width="1.2"/>
          <rect x="68" y="204" width="122" height="54" rx="8" fill="none" stroke="${line}" stroke-width="1.2"/>
        </g>
      `
    default:
      return `
        <path d="M470 310 C 540 210, 620 350, 790 140" fill="none" stroke="${accent}" stroke-width="2" opacity="0.85"/>
        <path d="M470 345 C 555 245, 635 385, 795 175" fill="none" stroke="${line}" stroke-width="1.4"/>
        <path d="M470 275 C 530 175, 610 315, 785 105" fill="none" stroke="${line}" stroke-width="1.2"/>
        <circle cx="675" cy="236" r="10" fill="${glow}" stroke="${accent}" stroke-width="1.5"/>
      `
  }
}

export function generateCourseCoverDataUri(course = {}) {
  const id = String(course.id || course.courseId || '')
  const title = String(course.title || '').trim()
  const parentTitle = String(course.parentTitle || '').trim()
  const childTitle = String(course.childTitle || '').trim()
  const lessonNum = Number(course.lessonNum) || 0

  const cacheKey = `${id}|${title}|${parentTitle}|${childTitle}|${lessonNum}`
  if (coverCache.has(cacheKey)) return coverCache.get(cacheKey)

  const seed = hashString(id || title || 'mbz-course')
  const palette = PALETTES[seed % PALETTES.length]
  const motifIndex = (seed >>> 4) % 6

  const { badge, heading } = splitCourseTitle(title, childTitle || parentTitle || '系统课程')
  const headingLines = wrapTitle(heading, 20, 2)
  const headingSize = headingLines.length === 1 && visualLength(headingLines[0]) <= 15 ? 42 : 34
  const badgeWidth = Math.max(88, Math.min(240, Math.round(visualLength(badge) * 10.5 + 34)))

  const metaParts = []
  if (parentTitle) metaParts.push(parentTitle)
  if (childTitle && childTitle !== badge) metaParts.push(childTitle)
  if (lessonNum > 0) metaParts.push(`${lessonNum} 课时`)
  const metaText = metaParts.join(' · ') || '码帮主学院 · 体系课程'

  const titleStartY = headingLines.length === 1 ? 228 : 206
  const titleSvg = headingLines
    .map(
      (line, idx) =>
        `<text x="52" y="${titleStartY + idx * (headingSize + 14)}" fill="${palette.ink}" font-size="${headingSize}" font-weight="600" letter-spacing="-0.5">${escapeXml(line)}</text>`
    )
    .join('')

  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 450" width="800" height="450">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="${palette.bg1}"/>
      <stop offset="100%" stop-color="${palette.bg2}"/>
    </linearGradient>
    <radialGradient id="spot" cx="82%" cy="30%" r="48%">
      <stop offset="0%" stop-color="${palette.glow}"/>
      <stop offset="100%" stop-color="transparent"/>
    </radialGradient>
  </defs>
  <rect width="800" height="450" fill="url(#bg)"/>
  <rect width="800" height="450" fill="url(#spot)"/>
  ${renderMotif(motifIndex, palette)}
  <g font-family="'PingFang SC','Hiragino Sans GB','Microsoft YaHei','Inter',sans-serif">
    <rect x="52" y="102" width="${badgeWidth}" height="34" rx="17" fill="${palette.badgeBg}"/>
    <text x="${52 + badgeWidth / 2}" y="124" text-anchor="middle" fill="${palette.badgeText}" font-size="15" font-weight="500" letter-spacing="0.5">${escapeXml(badge)}</text>
    ${titleSvg}
    <line x1="52" y1="348" x2="112" y2="348" stroke="${palette.accent}" stroke-width="2.5" stroke-linecap="round"/>
    <text x="52" y="384" fill="${palette.muted}" font-size="15" letter-spacing="0.4">${escapeXml(metaText)}</text>
  </g>
</svg>`

  const uri = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
  coverCache.set(cacheKey, uri)
  return uri
}
