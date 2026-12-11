# 组员 2 进度（sales_assistant）

> 只保留最新状态；完整设计见 `docs/contracts/api/sales.md`，汇报见群。

## 当前状态（2026-12-11）

- 分支 `sales_assistant`，基于 `main` `10e604b`；阶段 2 第一批（分类树接口 + domain 核心）已完成并提交。
- 全量门禁通过：`pytest` 148 passed、`ruff`、`lint-imports` 9 kept / 0 broken、前端 lint + build。

## 已完成

- `GET /api/v1/sales/subjects` 垂直切片：domain 解析 → `SubjectTreePort` → JSON 加载器（校验 + 进程内缓存）→ application 服务 → Pydantic schema → 路由；`data` 为一级分类数组。
- domain 模型：`Intent` / `ContactType` / `FollowStatus` / `DirectionStep` / `OptionLevel` / `FallbackReason` / `SubjectNode` / `SubjectTree` / `SubjectSelection` / `SubjectOption` / `CourseCard`（无 price/lessonNum）/ `FaqHit` / `ContactCandidate` / `LeadDraft` / `StoredLead` / `ConversationState` / `IntentDecision` / `ChatFacts`。
- domain 纯函数：`parse_subject_tree` / `find_root` / `find_child` / `apply_hints` / `next_step` / `selection_for` / `build_options` / `detect_contacts` / `validate_contact` / `fallback_text` / `to_course_card`。
- 9 个端口（分类器、分类树、课程、FAQ、回复生成、线索、VIP、会话记录、会话状态）。
- `tests/sales_assistant/` 52 个新用例（分类树/非法载荷、选择推进、联系方式、兜底话术、时长换算、loader、API 冒烟）。

## 已确认决策

- D-13 题型常量对营销无影响；D-18 FAQ 用 `EmbeddingsPort` + 本地 JSON 索引；D-20 `subjects.json` 唯一来源 + `GET /sales/subjects`；D-29 `sources` / `subjectOptions` 与统一溯源结构。
- `pyproject.toml` 的 import-linter 误报已由组长修复（`allow_indirect_imports = true`）。

## 运行的测试（真实结果）

- `scripts/check.ps1` → **CHECK PASSED**（ruff / pytest 148 / lint-imports 9-0 / frontend lint / frontend build）
- `.venv\Scripts\python.exe -m pytest -q` → **148 passed**

## 下一步

1. 等 PR 合并；合并后按需 rebase。
2. 阶段 2 剩余：FAQ 切块纯函数（配合 `data/faq/faq.md`）。
3. 阶段 3：`SalesChatService` 编排（注入 Fake 端口）+ 多轮分类引导 + 留资。
4. 前端：`frontend/src/views/chat/components/`（`useChatStream.js`、`ChatPanel.vue`）+ `views/chat/sales/`。

## 复现与环境备注

```powershell
$env:Path = "$PWD\.venv\Scripts;$env:Path"
$env:TEMP = "$PWD\.venv\tmp"; $env:TMP = $env:TEMP
pytest -q
powershell -ExecutionPolicy Bypass -File scripts/check.ps1
```

- **本机沙箱限制**：子进程（python / ruff）只能写工作区**根目录**，不能写子目录；格式化写回用文件编辑工具，`ruff format --check` 仍可校验。
- `pytest` 临时目录指向 `.venv\tmp`，避免回落到仓库根目录。
