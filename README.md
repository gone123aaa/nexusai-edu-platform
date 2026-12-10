# 码帮智 · 教育智能体平台

面向编程课教培场景的多智能体平台，覆盖「售前咨询 → 课后答疑 → 自主练习 / 章节考试 → 学情分析」，并提供后台管理端。后端采用 DDD 限界上下文 + Ports & Adapters 模块化单体（FastAPI），前端采用 Vue 3 + Vite + Element Plus。

## 快速开始（Windows PowerShell）

### 1. 环境准备

```powershell
# 1. 创建 Python 3.11 虚拟环境（以本机 Python 3.11 路径为准）
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. 复制本地配置（.env 不会提交到仓库）并初始化本地 SQLite 表结构
copy .env.example .env
.venv\Scripts\python.exe scripts/init_db.py
```

### 2. 启动后端（端口 8008）

```powershell
.venv\Scripts\python.exe -m uvicorn api.main:app --reload --port 8008
```

访问 http://127.0.0.1:8008/health 应返回 `{code: 0, message: "success", data: {"status": "ok"}, traceId: "..."}`。

### 3. 运行测试与提 PR 前检查

```powershell
# 仅跑后端单测
.venv\Scripts\python.exe -m pytest -q

# 提 PR 前完整检查（含 ruff、全量 pytest、import-linter、前端 lint/build）
powershell -ExecutionPolicy Bypass -File scripts/check.ps1

# 仅改后端时可跳过前端检查
powershell -ExecutionPolicy Bypass -File scripts/check.ps1 -SkipFrontend
```

## 必读文档

| 文档 | 说明 |
|---|---|
| [AGENTS.md](AGENTS.md) | 全体组员的编程 Agent 共用规范（必读） |
| [docs/decisions.md](docs/decisions.md) | 需求冲突裁决与工程约定（最高优先级） |
| [docs/architecture.md](docs/architecture.md) | 目录、分层、依赖规则、端口签名、数据表与接口总览 |
| [docs/team/ownership.md](docs/team/ownership.md) | 文件归属表（只改自己归属的文件） |
| [docs/team/git-workflow.md](docs/team/git-workflow.md) | Git 分支、rebase、冲突处理与 PR 操作手册 |
| [docs/team/tasks/](docs/team/tasks/) | 组员 1–5 各自的任务清单（范围与分阶段计划） |
| [docs/team/agent-prompts.md](docs/team/agent-prompts.md) | 组员 1–5 直接发给编程 Agent 的开工提示词 |
| [docs/contracts/README.md](docs/contracts/README.md) | API 契约与端口契约目录说明 |
| [docs/码帮智 · 教育智能体平台需求规格说明书.md](docs/码帮智 · 教育智能体平台需求规格说明书.md) | 业务需求与验收口径（FR / ACC） |
| [docs/分组项目规划.md](docs/分组项目规划.md) | 6 人分工与 10 天计划 |
