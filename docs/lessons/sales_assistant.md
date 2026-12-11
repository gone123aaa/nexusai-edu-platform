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

### 2026-12-11｜意图评估标签歧义（方向 vs 课程）

- **测试反馈**：真实评估 18/21，3 条失败集中在「人工智能」「人工智能方向怎么样」「已选一级后问有哪些课程」。
- **原因**：`direction_guide` 与 `course_intro` 在「只报一级 / 问方向」时，服务层的下一步动作相同（都追问二级），单看 intent 标签会把等价行为判成错误；不是模型能力问题。
- **实际改动**：保留基线，**不因 3 条歧义样本调 prompt**；后续评估增加「期望下一步动作」维度。
- **验证**：人工核对 3 条的 actual + state：`selection_for` 为空时应用层统一走追问二级。
- **复用候选**：评估指标要贴近用户可见行为（next action），避免被等价意图标签带偏。

### 2026-12-11｜Fake LLM 下意图分类必然降级

- **现象**：`LLM_PROVIDER=fake` 时分类器收到 `ok`，两次 JSON 解析失败后降级为 `direction_guide`。
- **说明**：这是预期降级链路，用于验证错误路径；**不能**用它判断意图识别质量。
- **复用候选**：评估/演示语义能力必须用真实模型；Fake 只用于链路与异常路径测试。真实评估前先报预计调用次数。
