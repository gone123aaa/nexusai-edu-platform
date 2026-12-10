# 组员 1 进度（自主练习 / 章节考试 / 出题 / 批改）

> 保持简短、以最新状态为主。新增记录写在上方，旧记录可滚动精简。

## 2026-12-10｜P1 Day1 契约冻结（进行中，待组长审核）

**当前阶段**：P1 契约定稿已写入，等待开发者转交组长审核冻结；**未开始任何 Python 代码改动**。

**分支与环境**（2026-12-10 更新：已弃用 conda，改用项目根 `.venv`）
- 分支：`feat/self_practice-contracts`（已删除旧的 `lk_init_project`，与 main 同步、无独有提交）。
- Python：本机新装 Python **3.11.9**（`py -3.11`），项目根 `.venv` 由此解释器创建，符合 AGENTS.md §5。旧的 3.13 `.venv` 已重命名为 `.venv_313_old`（待开发者确认后清理）。
- 依赖：`pip install -r requirements.txt` 已完成（用阿里云镜像，见下）。
- pip 源：用户级 `pip.ini`（`C:\Users\Windows\AppData\Roaming\pip\pip.ini`）已从不可用的清华源改为 `https://mirrors.aliyun.com/pypi/simple/` + `trusted-host=mirrors.aliyun.com`。
- 基线：`pytest -q` → 23 passed；`ruff check .` → All checks passed；`lint-imports` → 9 contracts kept, 0 broken。
- 注意：`python -m importlinter` 不可用，须用 `Scripts/lint-imports.exe`。
- 前端：`npm install` + `npm ci` 均成功（1877 包），`frontend lint` PASS；`frontend build` FAIL——`package.json` 缺 `build` 脚本（旧 Vue2 骨架，组员5尚未迁移 Vite），属组员5归属，已上报变更申请，`package-lock.json`/`node_modules/` 均被 `.gitignore` 忽略、未进工作区。

**本轮改动的文件（均在本人归属范围）**
- `docs/contracts/ports.md`：定稿补全（端口签名 + Question 字段约束 + 代码填空规范化 + 计分规则 + 异常约定 + 开放项）。
- `docs/contracts/api/practice.md`（新建）：6 接口契约 + 通用结构 + 偏离说明。
- `docs/progress/member1.md`（本文件，新建）。

**已确认决策（开发者，2026-12-10）**
- 联调全程 Fake：`FakeLLMAdapter` + Fake 端口 + 录制脱敏响应；不真实调用 DeepSeek / mbz 网络；本阶段不写、不跑 `@pytest.mark.live`。
- 一切以 `docs/team/member1.md` 为准；`shared/` 与 `models/practice.py` 不直接改，需要改走变更申请。

**本模块自行决定（AGENTS.md §2 已批准范围内，待组长复核）**
- 主观题 `isCorrect = score >= 0.6`；分值精度 2 位小数（ROUND_HALF_UP）。
- 代码填空规范化：strip → 连续空白折叠为单空格 → 单/双引号等价 → 大小写敏感。
- `pending_review` 题不计入 `totalScore`/`fullScore`，单列 `pendingReviewCount`。
- 业务错误码 40010/40011/40012 暂用 `BadRequestError(code=...)` 传递，不改组长文件。

**待组长裁决（不阻塞 P2/P3）**
- D-19 T1：`VIDEO_COMPLETED_PROGRESS_THRESHOLD`（测试账号 progress 全为 0）。
- 40010/40011/40012 是否需要专用异常类（现由 `shared/common/exception/base.py` 负责，组长所有）。

**下一步**
- 组长审核冻结两份契约后进入 P2（Day2）：`self_practice/domain` 纯函数 + 三上下文端口，先写失败单测；`pytest tests/self_practice -q` 验证。

**复现命令**
- 全量基线：`.venv/Scripts/python.exe -m pytest -q`
- 依赖检查：`.venv/Scripts/lint-imports.exe`
- 完整门禁：`powershell -ExecutionPolicy Bypass -File scripts/check.ps1`（当前仅 frontend build FAIL，属组员5）
