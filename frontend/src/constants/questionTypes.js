// 题型常量：与后端 shared/common/constants/question_types.py（D-13）严格对齐。
// 值（value）是契约字段，展示文案（label）仅供后台管理界面使用。
export const QUESTION_TYPES = [
  { value: 'multi_choice', label: '多选题' },
  { value: 'short_answer', label: '简答题' },
  { value: 'scenario', label: '情景题' },
  { value: 'code_fill', label: '代码填空题' }
]

export const QUESTION_TYPE_VALUES = QUESTION_TYPES.map((item) => item.value)
