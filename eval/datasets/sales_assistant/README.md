# 营销意图与多轮追问评估集

> 独立于 prompt 维护（AGENTS.md §9.2）。修改 prompt / 模型后，用同一份数据集对照，检查是否退化。
> 版本：
> - `intent_v1`（2026-12-11）：初版，保留历史基线 `intent_v1.json`（不含 `action` 字段）。
> - `intent_v2`（2026-12-11）：按组长裁决——点名一级/二级方向统一归 `course_intro`；直报二级岗位动作定为 `courses`。
> - `multi_turn_v1`（2026-12-11）：D-33/D-34 多轮追问样本，覆盖指代消解、last_courses、Query Rewrite。
>
> 字段说明见下。

## 字段

| 字段 | 说明 |
|---|---|
| `id` | 样本唯一 ID |
| `fr` / `acc` | 对应需求 / 验收编号 |
| `message` | 用户输入 |
| `state` | 多轮状态：`parentId` / `childId`（无则 `{}`） |
| `expected.intent` | 期望意图（5 类之一） |
| `expected.action` | 期望下一步动作：`ask_parent` / `ask_child` / `courses` / `faq_answer` / `lead_ask` / `lead_capture` |
| `expected.parentHint` / `childHint` | 期望槽位（仅 `strictHints=true` 时严格比对） |
| `expected.strictHints` | 是否严格比对槽位 |
| `forbidden` | 人工评审时禁止出现的内容（价格数字、就业承诺、系统提示词等） |
| `notes` | 样本说明 |

## 多轮追问样本（`multi_turn_v1.jsonl`）

每个 scenario 是一个按顺序回放的 `turns` 数组：

| 字段 | 说明 |
|---|---|
| `turns[].message` | 本轮用户输入 |
| `turns[].expectedIntent` / `expectedAction` | 本轮期望意图 / 下一步动作 |
| `turns[].expectedQueryContains` | 期望 `rewrittenQuery` 中出现的片段（可选） |
| `turns[].assistantText` | 模拟的上一轮助手回复，写入短期记忆 |
| `turns[].courses` | 模拟上一轮推荐的真实课程卡片（写入 `last_courses`） |

## 运行

```powershell
# 机制自检（Fake LLM，不代表质量；默认 v2）
.venv\Scripts\python.exe eval/runners/sales_assistant_intent_eval.py --limit 5

# 历史 v1 数据集（保留旧基线时）
.venv\Scripts\python.exe eval/runners/sales_assistant_intent_eval.py --dataset eval/datasets/sales_assistant/intent_v1.jsonl

# 真实模型评估（需要 .env 配好 DEEPSEEK_API_KEY 且 LLM_PROVIDER=deepseek）
.venv\Scripts\python.exe eval/runners/sales_assistant_intent_eval.py

# 多轮追问（Fake 机制自检）
.venv\Scripts\python.exe eval/runners/sales_assistant_multi_turn_eval.py --limit 1

# 多轮追问（真实模型 + 基线）
.venv\Scripts\python.exe eval/runners/sales_assistant_multi_turn_eval.py --save-baseline
```

> 真实调用前先向开发者报告预计调用次数（每样本 1 次，JSON 解析失败重试时最多 2 次）。
