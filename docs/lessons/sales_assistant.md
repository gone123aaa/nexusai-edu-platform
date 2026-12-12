# sales_assistant 经验记录

> 按 AGENTS.md §11.1 记录人工测试反馈与修复；开发期可复用的经验也记在这里。持续追加，不覆盖。

### 2026-12-11｜SSE 解析器 CRLF 跨读取丢失换行

- **测试反馈**：Node 冒烟「CRLF 跨读取」用例失败，只收到 `truncated`。
- **原因**：分块边界落在 `\r` 与 `\n` 之间时，解析器把 `\r` 和下一块的 `\n` 都丢弃，等于吞掉一个换行，帧边界消失。
- **实际改动**：`frontend/src/views/chat/components/sseParser.js` 在 pendingCR 分支补回一个 `\n`。
- **验证**：`node --test frontend/tests/sseParser.test.mjs` 9 个用例全通过（含任意字符切分、中文多字节）。
- **复用候选**：任何增量行协议解析，跨块边界都要保留「半个换行」的状态，不能直接 normalize 丢弃。

### 2026-12-11｜pytest 测试文件重名导致收集失败

- **测试反馈**：全量 pytest 报 `import file mismatch`，`tests/sales_assistant/.../test_repositories.py` 与 `tests/admin_console/test_repositories.py` 冲突。
- **原因**：`tests/` 下没有 `__init__.py`，不同目录的同名测试模块被 pytest 当作同一个模块。
- **实际改动**：重命名为 `test_sales_repositories.py`。
- **验证**：`pytest -q` 全量通过（381→389 用例）。
- **复用候选**：新增测试文件用「上下文前缀」命名（如 `test_sales_*.py`），避免跨目录重名。

### 2026-12-11｜槽位 hint 是自由文本，精确匹配会漏

- **测试反馈**：动作维度重算发现 sample 007 模型返回 `childHint="大模型应用开发"`（少了「岗」），`find_child` 精确匹配失败，服务重复追问二级。
- **原因**：分类器上下文里没有提供规范选项列表，模型凭记忆写名称；自由文本与分类树标题不完全一致。
- **实际改动**：`LlmIntentClassifier` 注入 `subjectOptions`（parents + children），prompt 要求逐字复制；`interface/dependencies.py` 与 `eval/runners` 都传 tree port。
- **验证**：真实重跑 21 次（另 1 次无效运行：runner 首次漏传 tree port，已丢弃，累计 42 次调用）。sample 007 `childHint` 精确为「大模型应用开发岗」；005/007 现在直接给出 parent+child → 动作变 `courses`（数据集标签仍为 `ask_parent`，待人工复核）；intent 18/21、action 19/21 与旧基线持平；003/006/008 由失败转通过。
- **复用候选**：任何 LLM 槽位输出都要把候选集放进上下文，并用精确匹配校验；不要用模糊/前缀匹配掩盖模型没对齐的问题。

### 2026-12-11｜多轮追问：没有课程时不应期望课程指代

- **测试反馈**：`multi_turn_v1` 场景 002 第 3 轮「第一门课难吗」`rewrittenQuery=null`，期望包含「前端开发」。
- **原因**：该场景只选了一级方向、尚未展示任何课程，`last_courses` 为空；「第一门课」没有真实指代对象，期望模型补出方向属于数据集要求过严，不是模型缺陷。
- **实际改动**：保留真实基线（query 3/4），不为此改 prompt；下一版把该场景改为「先展示课程再追问」，或去掉该轮的 `expectedQueryContains`。
- **验证**：该轮 intent / action 都正确（`study_faq` / `faq_answer`），只有 query 检查失败。
- **复用候选**：多轮评估的指代样本必须先保证上下文里存在被指代对象，否则测的是猜测而不是消解。

### 2026-12-11｜意图标签口径：方向 vs 课程

- **测试反馈**：v1 真实评估 18/21，失败集中在「人工智能」「人工智能方向怎么样」「已选一级后问有哪些课程」。
- **原因**：`direction_guide` 与 `course_intro` 的边界未定义；服务层下一步动作相同，单看 intent 标签会把等价行为判成错误。
- **实际改动**：组长裁决——点名一级/二级方向归 `course_intro`，直报二级岗位动作 `courses`；据此建 `intent_v2`，prompt 明确边界，`apply_hints` 支持二级岗位全局解析父级。v1 数据集与基线保留不动。
- **验证**：v2 真实评估 21 次：intent 20/21 = 95.24%，action 21/21 = 100%，strict 1.0；剩余 021「已选一级后问课程」模型仍判 `direction_guide`，但动作 `ask_child` 正确，无用户可见差异，未再针对性调 prompt。
- **复用候选**：评估指标要贴近用户可见行为（next action）；标签口径由业务方裁决后再建新版本，不直接改旧基线。

### 2026-12-11｜Fake LLM 下意图分类必然降级

- **现象**：`LLM_PROVIDER=fake` 时分类器收到 `ok`，两次 JSON 解析失败后降级为 `direction_guide`。
- **说明**：这是预期降级链路，用于验证错误路径；**不能**用它判断意图识别质量。
- **复用候选**：评估/演示语义能力必须用真实模型；Fake 只用于链路与异常路径测试。真实评估前先报预计调用次数。

### 2026-12-12｜行业岗位/就业类 FAQ 被误路由至 `course_intro` 及部分覆盖问句回复抖动

- **测试反馈**：① 问「AI有哪些岗位？哪些前途好？」或「AI有哪些岗位」时未召回 `faq.md` 原文，反而输出了课程卡片；② 问「包就业吗？」召回 3 条就业类 FAQ（0.58 / 0.56 / 0.54），但回答不稳定，时而结合服务期作答、时而直接回复无准确信息。自动化单测用 Fake 意图分类器，未覆盖真实 LLM 对新 32 条 FAQ 中「行业岗位/就业前景/顾虑」主题的边界判断。
- **原因**：① 实测本地 BGE-M3 对「AI有哪些岗位？」召回分数高达 0.727~0.801，问题不在检索，而在 `prompts/intent.md` 将含方向词的问句一律导向 `course_intro` 且未将「行业岗位、就业前景、薪资、就业保障、常见顾虑」纳入 `study_faq` / `enrollment_faq` 定义；同时不能改为「先查 FAQ 再查课程」，因为实测「大模型算法开发岗有什么课」（0.659）与「我想学编程」（0.594）在 FAQ 向量分数上高于「包就业吗？」（0.578），存在不可分重叠区。② `prompts/faq.md` 未明确「片段部分覆盖相关事实时先答已有事实、再澄清未覆盖承诺」，导致模型在部分命中场景下输出摇摆。
- **实际改动**：泛化修订 `contexts/sales_assistant/infrastructure/prompts/intent.md`（明确平台课程咨询 vs 行业岗位/前景/就业/顾虑的语义边界）与 `contexts/sales_assistant/infrastructure/prompts/faq.md`（明确部分覆盖场景先述已有事实再澄清未覆盖部分），并在 `tests/sales_assistant/unit/` 补齐契约与多轮路由单测。
- **验证**：`scripts/check.ps1` 全量门禁通过（`pytest` 488 passed、`lint-imports` 9 kept）；真实 DeepSeek + 本地 BGE-M3 复测 11 次：8/8 意图分类全部通过（含已选岗位上下文下的「AI有哪些岗位？哪些前途好？」「AI有哪些岗位」「AI会是泡沫吗」，同义变体「前端和后端有什么区别」「35岁还能转行学编程吗」「包就业吗？」，以及反例「人工智能有哪些课程」「大模型算法开发岗有什么课」），「包就业吗？」连续 3 次回复 3/3 稳定一致。当前状态：已验证通过。
- **复用候选**：意图分类器与向量检索分工时，必须先在真实索引上测量跨意图分数分布再决定是否短路路由；对存在分数重叠区的场景，应通过清晰语义边界（而非硬编码关键词或简单先查向量）解决。
