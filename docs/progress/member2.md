# 组员 2 进度（sales_assistant）

> 只保留最新状态；完整设计见 `docs/contracts/api/sales.md`，汇报见群。

## 当前状态（2026-12-10）

- 分支 `sales_assistant`，已同步 `origin/main`（`b4bf472`：Vite 前端骨架 + 门户迁移 + admin 契约 + D-13/D-18/D-20/D-29 修订 + teaching 契约冻结）。
- 阶段：Day 1（契约 + 种子数据）。**尚未开始写实现代码**。
- 环境：`.venv` 已建好（Python 3.11.18），后端门禁通过。

## 已完成

- 只读检查：AGENTS、decisions、architecture、contracts、SRS 相关段落、`shared/` 与 `api/` 实际代码。
- `docs/contracts/api/sales.md` v0.4：
  - SSE 三事件、`done` 字段、`sources` / `subjectOptions` 结构；
  - 新增免登录 `GET /api/v1/sales/subjects`（D-20）：`data` 为分类树数组本身，`icon` 用 Element Plus 组件名；
  - 写入语义（同事务成对写、失败不留半轮）、降级口径、错误码；
  - 已按 main 合并后的 D-18 / D-20 / D-29 与 `architecture.md` §8.1 / §8.2 对齐。
- `data/seed/subjects.json`：4 个一级 / 11 个二级（D-20 实测 id），`icon` 已改为 `Cpu` / `Monitor` / `Connection` / `Coin`，与门户 `iconMap` 一致。
- `.venv` + `requirements.txt` 全部依赖安装完成（66 个包）。

## 已确认决策

- **D-13**：题型常量唯一定义在 `shared/common/constants/question_types.py`；**对营销模块无影响**。
- **D-18**（修订）：FAQ 检索用 `EmbeddingsPort` + 本地 JSON 向量索引 + 余弦；Milvus Lite 仅作可选适配器。
- **D-20**（修订）：`data/seed/subjects.json` 唯一来源；`GET /api/v1/sales/subjects` 供门户课程页调用，前端不再维护 `subjects.js`。
- **D-29**（修订）：营销 `done` 允许可选 `sources`（默认 `[]`）与 `subjectOptions`；`sources` 公共字段 `title` / `snippet` / `score`，营销扩展 `faqId`。
- 与组员 3 对齐：`delta` / `done` / `error` 分帧、同事务成对写、`source` 隔离、公共解析器归组员 2；teaching 契约已冻结。

## 前端现状（main 已合并 Vite 骨架）

- 已有且归我维护：`frontend/src/api/sales.js`（目前只有 `getSubjectTree`）、`frontend/src/router/modules/chat.js`（占位 `export default []`）、`frontend/mock/sales.js`（分类树 mock）。
- **缺失、需要我新建**：`frontend/src/views/chat/`（`index.vue` + `components/` + `sales/`）。聊天 UI 阶段开始前先补这三块。
- 前端分类树已改为 `App.vue` 顶层调 `loadSubjectTree()`，消费 `res.data` 数组；我的接口契约已按此对齐。

## 运行的测试（真实结果）

- `.venv\Scripts\python.exe -m pytest -q` → **26 passed**
- `.venv\Scripts\python.exe -m ruff check .` → **All checks passed**
- `.venv\Scripts\lint-imports.exe` → **9 kept, 0 broken**
- `scripts/check.ps1 -SkipFrontend` → **PASS**（frontend SKIP：`node_modules` 未安装；需要时在 `frontend/` 执行 `npm install` 后跑完整门禁）
- `.venv\Scripts\python.exe -m pip check` → **No broken requirements found**

## 未完成 / 下一步

1. 得到授权后提交 `docs/contracts/api/sales.md`、`data/seed/subjects.json`、`docs/progress/member2.md`，push `sales_assistant` 并开 PR 冻结。
2. 冻结后进入阶段 2：domain 纯函数 + 端口（TDD）。
3. 前端阶段：新建 `views/chat/` 三块，先接 mock 再换真实 SSE。

## 复现与环境备注

```powershell
git branch --show-current
git log --oneline HEAD..origin/main
.venv\Scripts\python.exe -m pytest -q
powershell -ExecutionPolicy Bypass -File scripts/check.ps1 -SkipFrontend
```

- **本机沙箱限制**：子进程 Python 不能写 `C:\Users\...\AppData\Local`（pip cache / TEMP 都会被拒）。运行 pip / pytest 前需把 `TEMP`、`TMP` 指到工作区内可写目录，例如：

```powershell
$env:TEMP = "$PWD\.venv\tmp"; $env:TMP = $env:TEMP
```

  否则 pip 会挂起、pytest 的临时目录会回落到仓库根目录。
