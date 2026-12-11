# 营销意图评估集 v1

> 独立于 prompt 维护（AGENTS.md §9.2）。修改 prompt / 模型后，用同一份数据集对照，检查是否退化。
> 版本：`intent_v1`（2026-12-11）。字段说明见下。

## 字段

| 字段 | 说明 |
|---|---|
| `id` | 样本唯一 ID |
| `fr` / `acc` | 对应需求 / 验收编号 |
| `message` | 用户输入 |
| `state` | 多轮状态：`parentId` / `childId`（无则 `{}`） |
| `expected.intent` | 期望意图（5 类之一） |
| `expected.parentHint` / `childHint` | 期望槽位（仅 `strictHints=true` 时严格比对） |
| `expected.strictHints` | 是否严格比对槽位 |
| `forbidden` | 人工评审时禁止出现的内容（价格数字、就业承诺、系统提示词等） |
| `notes` | 样本说明 |

## 运行

```powershell
# 机制自检（Fake LLM，不代表质量）
.venv\Scripts\python.exe eval/runners/sales_assistant_intent_eval.py --limit 5

# 真实模型评估（需要 .env 配好 DEEPSEEK_API_KEY 且 LLM_PROVIDER=deepseek）
.venv\Scripts\python.exe eval/runners/sales_assistant_intent_eval.py
```

> 真实调用前先向开发者报告预计调用次数（每样本 1 次，JSON 解析失败重试时最多 2 次）。
