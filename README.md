# 星枢学院 · NexusAI（教育智能体平台）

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
