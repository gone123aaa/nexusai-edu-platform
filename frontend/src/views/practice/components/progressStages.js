// 出题/批改等待弹窗的阶段文案与计时格式化纯函数。
// 阶段按等待秒数平滑推进，只展示真实语义步骤，不编造百分比或已生成题数。

export const WAIT_HINT = '请勿关闭或刷新页面，避免重复占用每日次数'
export const COMFORT_HINT = '题目数量较多，正在深度校验与组卷，请再稍候片刻…'
export const COMFORT_THRESHOLD = 35

// at 为该阶段开始高亮的秒数阈值（含），与后端真实处理阶段语义对齐。
const STAGE_SETS = {
  practice: [
    { at: 0, text: '校验今日限额与读取已选视频知识点' },
    { at: 3, text: 'AI 正在根据所选知识点并行生成多题型题目' },
    { at: 20, text: '正在校验题目结构、代码填空语法并组装试卷' }
  ],
  exam: [
    { at: 0, text: '校验考试限额与聚合全课视频摘要' },
    { at: 3, text: 'AI 正在生成 27 道全题型章节试卷（含历史题干去重）' },
    { at: 25, text: '正在校验试卷结构与代码语法并写入考卷' }
  ],
  grading: [
    { at: 0, text: '正在进行客观题与代码填空确定性判分' },
    { at: 3, text: 'AI 正在逐题批改主观题并生成点评' }
  ]
}

function toSeconds(value) {
  const seconds = Number(value)
  return Number.isFinite(seconds) && seconds > 0 ? seconds : 0
}

export function formatElapsed(value) {
  const seconds = Math.floor(toSeconds(value))
  if (seconds < 60) return `已等待 ${seconds} 秒`
  return `已等待 ${Math.floor(seconds / 60)} 分 ${seconds % 60} 秒`
}

export function stagesFor(scene) {
  return STAGE_SETS[scene] || STAGE_SETS.practice
}

// 各阶段状态：index < active 为已完成，index === active 为当前进行中，其余待开始。
export function stageStates(scene, seconds) {
  const stages = stagesFor(scene)
  const elapsed = toSeconds(seconds)
  let active = 0
  stages.forEach((stage, index) => {
    if (elapsed >= stage.at) active = index
  })
  return stages.map((stage, index) => ({
    text: stage.text,
    state: index < active ? 'done' : index === active ? 'active' : 'pending'
  }))
}

export function needComfort(seconds) {
  return toSeconds(seconds) >= COMFORT_THRESHOLD
}
