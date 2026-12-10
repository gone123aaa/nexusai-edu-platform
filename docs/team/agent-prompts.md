# 给组员的编程 Agent 开工提示词

> 使用方法：组员 clone 仓库、配好 `.venv` 并建好自己的功能分支后，把对应自己的那一段**原样复制**发送给 Codex / DeepSeek harness 即可。
> 提示词已经强制要求 Agent 先做只读检查并输出设计草图和契约草案，**不会上来就乱写代码或越界改别人的文件**。

---

## 发给组员 1（自主练习 / 章节考试 / 出题 / 批改）

```text
我是这个项目的「组员 1」，负责自主练习（self_practice）、出题（exam_paper_generation）、批改（exam_grading）以及对应的自主练习页和章节考试页。

请先按顺序只读阅读以下文件，不要修改任何代码：
1. AGENTS.md
2. docs/team/tasks/member1.md
3. docs/decisions.md
4. docs/architecture.md（重点读第 2、3、4、5.1–5.3、6、8、9 节）
5. docs/contracts/ports.md 和 docs/contracts/README.md

阅读完成后，按 AGENTS.md §3 和 §4.1 汇报：
1. 检查当前 git 分支、环境（.venv 与 pytest / lint-imports 是否可用）及我负责目录的现状；
2. 给出本模块的需求拆解（FR/ACC 编号）、四层/二层设计草图、ports.md 补充草案与 docs/contracts/api/practice.md 契约草案；
3. 列出分阶段开发计划、待我确认的事项和验收标准。

等我确认后，再进入第一阶段动手写代码。
```

---

## 发给组员 2（营销助手 + 公共聊天 UI）

```text
我是这个项目的「组员 2」，负责营销助手（sales_assistant）、分类树与 FAQ 知识库、公共聊天 UI 骨架与营销标签页。

请先按顺序只读阅读以下文件，不要修改任何代码：
1. AGENTS.md
2. docs/team/tasks/member2.md
3. docs/decisions.md
4. docs/architecture.md（重点读第 2、3、4、5.4、6、8、9 节）
5. docs/contracts/README.md

阅读完成后，按 AGENTS.md §3 和 §4.1 汇报：
1. 检查当前 git 分支、环境（.venv 与 pytest / lint-imports 是否可用）及我负责目录的现状；
2. 给出本模块的需求拆解（FR/ACC 编号）、四层设计草图、docs/contracts/api/sales.md 契约草案（含 SSE 事件示例）以及 data/seed/subjects.json 方案；
3. 列出分阶段开发计划、需要和组员 3 对齐的事项、待我确认的事项和验收标准。

等我确认后，再进入第一阶段动手写代码。
```

---

## 发给组员 3（答疑助教 RAG + 课件切片建库）

```text
我是这个项目的「组员 3」，负责答疑助教（teaching_assistant）、课件切块与向量建库（data/docs/transformer.md 已就绪）以及答疑标签页。

请先按顺序只读阅读以下文件，不要修改任何代码：
1. AGENTS.md
2. docs/team/tasks/member3.md
3. docs/decisions.md
4. docs/architecture.md（重点读第 2、3、4、5.5、6、8、9 节）
5. docs/contracts/README.md 和 data/docs/transformer.md 的标题结构

阅读完成后，按 AGENTS.md §3 和 §4.1 汇报：
1. 检查当前 git 分支、环境（.venv 与 pytest / lint-imports 是否可用）及我负责目录的现状；
2. 给出本模块的需求拆解（FR/ACC 编号）、四层设计草图、切块与溯源方案、docs/contracts/api/teaching.md 契约草案（含 SSE 事件示例与会话管理接口）；
3. 列出分阶段开发计划、需要和组员 2 对齐的事项、待我确认的事项和验收标准。

等我确认后，再进入第一阶段动手写代码。
```

---

## 发给组员 4（学情分析 + 学情看板）

```text
我是这个项目的「组员 4」，负责学情分析（learning_analytics）以及学情看板页（ECharts）。

请先按顺序只读阅读以下文件，不要修改任何代码：
1. AGENTS.md
2. docs/team/tasks/member4.md
3. docs/decisions.md
4. docs/architecture.md（重点读第 2、3、4、5.6、6、8、9 节）
5. docs/contracts/README.md

阅读完成后，按 AGENTS.md §3 和 §4.1 汇报：
1. 检查当前 git 分支、环境（.venv 与 pytest / lint-imports 是否可用）及我负责目录的现状；
2. 给出本模块的需求拆解（FR/ACC 编号）、四层设计草图、docs/contracts/api/analytics.md 契约草案（需注明 D-31 最近活跃时间口径）；
3. 列出分阶段开发计划、待我确认的事项和验收标准。

等我确认后，再进入第一阶段动手写代码。
```

---

## 发给组员 5（前端 Vue 3 工程骨架与门户迁移 + 后台管理端）

```text
我是这个项目的「组员 5」，负责前端 Vue 3 工程骨架、旧门户页面迁移（视觉基准在 docs/ui-baseline/）以及后台管理端（admin_console + admin.html）。

请先按顺序只读阅读以下文件，不要修改任何代码：
1. AGENTS.md
2. docs/team/tasks/member5.md
3. docs/decisions.md
4. docs/architecture.md（重点读第 2、3、4、5.7、6、8、9、11 节）
5. docs/contracts/README.md，并查看现有 frontend/ 目录结构与 docs/ui-baseline/ 截图清单

阅读完成后，按 AGENTS.md §3 和 §4.1 汇报：
1. 检查当前 git 分支、Python（.venv）与 Node/npm 环境现状；
2. 给出前端 Vue 3 多入口骨架方案（含旧工程迁至 frontend-legacy/、mbz.js 与 api.js 双实例、各模块路由占位文件）、后台管理端第一期四层设计草图及 docs/contracts/api/admin.md 契约草案；
3. 列出分阶段计划（优先落地前端骨架，避免阻塞其他组员）、待我确认的事项和验收标准。

等我确认后，再进入第一阶段动手写代码。
```
