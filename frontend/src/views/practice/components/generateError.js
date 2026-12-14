// 出题失败（模型/后台崩溃）的前端判定与文案，供自主练习与章节考试共用。
// 纯函数，无 Vue/Element 依赖，便于 node --test 直接验证。

// 默认提示：模型或后台不可用、返回空题目等场景统一文案（需求“当前网络繁忙”）。
export const GENERATE_BUSY_MESSAGE = '当前网络繁忙，出题暂时失败，请稍后重试'

/**
 * 判断出题响应是否包含有效题目。
 * 后端出题异常时仍可能返回 { practiceId, questions: [] }；此时不能进入作答页。
 */
export function hasQuestions(data) {
  return Array.isArray(data?.questions) && data.questions.length > 0
}

/**
 * 生成错误弹窗展示文案：后端返回了可读错误就用它，否则回退到统一繁忙文案。
 */
export function resolveErrorMessage(message) {
  const text = typeof message === 'string' ? message.trim() : ''
  return text || GENERATE_BUSY_MESSAGE
}
