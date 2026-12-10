# 后端端口契约（ports.md）

> 状态：**待冻结（Day 1 下午前由组员 1 核对并定稿，组长审核后改为「已冻结」）**。
> 端口由消费者 `self_practice` 在 `contexts/self_practice/domain/ports.py` 中定义，由生产者 `exam_paper_generation` 和 `exam_grading` 实现（消费者驱动契约）。

## 1. 初稿依据

共享类型与端口签名初稿见 `docs/architecture.md` §5.1：

- 枚举与映射：`QuestionType`、`FRONTEND_TYPE`、`GradeStatus`（D-13）
- 共享数据结构：`QuestionCounts`、`VideoContent`、`Question`、`GradeResult`
- 跨上下文端口：`QuestionGenerationPort`、`GradingPort`

## 2. 组员 1 冻结前需要补全的细节

1. `Question` 各题型字段的必填 / 可空约束与校验规则（例如不定项 `options` 固定 4 项、代码填空 `code` 中的 `___(N)___` 与 `reference_answer` 长度一致）。
2. `GradingPort.grade` 中代码填空逐空比对前的文本规范化规则（去首尾空白、是否区分大小写 / 引号风格等，D-11）。
3. 计分规则（单题满分、代码填空按空位比例得分的计算精度、主观题 0–1 分值口径）。
4. 异常约定：出题失败重试一次后丢弃（ACC-012）；批改异常返回 `GradeStatus.PENDING_REVIEW` 而不抛异常中断其他题（ACC-013）。
