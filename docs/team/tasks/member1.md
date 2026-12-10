# 组员 1 任务清单：自主练习 / 章节考试 / 出题 / 批改

> 本文件只描述**你**的任务边界，防止编程 Agent 误做其他人的模块或改到别人的文件。
> 通用规则以 `AGENTS.md` 和 `docs/decisions.md` 为准。

## 1. 你的负责范围

- **后端**：`contexts/self_practice/`（四层编排者）、`contexts/exam_paper_generation/`（二层出题生产者）、`contexts/exam_grading/`（二层批改生产者）
- **前端**：自主练习页（`frontend/src/views/practice/`）、章节考试页（`frontend/src/views/exam/`）、`frontend/src/api/practice.*`、`frontend/src/router/modules/practice.*`、`frontend/mock/practice.*`
- **测试**：`tests/self_practice/`、`tests/exam_paper_generation/`、`tests/exam_grading/`
- **评估**：`eval/datasets/self_practice/`（出题 JSON 合格率与题型数量、主观题批改一致性、代码填空判分一致性）
- **个人文档**：`docs/progress/member1.md`、`docs/lessons/self_practice.md`、`contexts/*/README.md`

**不要修改**：`api/`、`shared/`（需要改 `models/practice.py` 或错误码请提变更申请）、其他 4 位组员的任何文件。

## 2. 你的需求与决策依据

- **功能需求**：自主练习 `FR-010 ~ FR-021`、章节考试 `FR-036 ~ FR-040`
- **验收标准**：`ACC-007 ~ ACC-013`、`ACC-015 ~ ACC-017`
- **必须遵守的裁决**（见 `docs/decisions.md`）：
  - **D-06 / D-07 / D-19 / D-30**：出题内容由**后端**通过 `MbzClient` 实时调用 `getFrontVideoList` 读取，前端不上传课程内容；学员身份通过 `current_student` 解析，不传 `studentId`。
  - **D-08**：自主练习时长范围 **45–120 分钟**（含边界），不做分级准入；校验顺序：每日限额 → 时长范围 → 调用 LLM。
  - **D-09**：自主练习复用 `status=active` 且 `origin=practice` 的历史题并打乱顺序，缺口再调用 LLM 补齐并入库；**章节考试每次重新出题，不复用**。
  - **D-10**：自主练习依据视频 `courseDocument`，按清洗后总字数映射基础题量（`<1500 → 10+3`、`1500–4000 → 12+4`、`>4000 → 15+5`，场景固定 1 道）；章节考试依据全部视频的 `summary`，固定 `20/5/1/1`。
  - **D-11**：代码填空由大模型依据知识点生成（不要求原文含代码块），自主练习占总题量约 30%（向下取整、至少 1 道，从不定项扣）；必须校验空位编号连续、Python 答案填回后 `ast.parse` 语法合法；判分逐空比对按比例给分。
  - **D-13**：存储枚举（`multi_choice / short_answer / scenario / code_fill`）与前端枚举（`indefinite / essay / scenario / code`）的映射**只在 `self_practice/domain` 的一个常量模块定义**。
  - **D-23**：只有 `self_practice/interface/dependencies.py` 可以导入生产者的 infrastructure；`self_practice` 的 domain/application 禁止导入生产者。

## 3. 你的接口与已就绪资源

- **已预注册路由**：`contexts/self_practice/interface/routes.py`（前缀 `/api/v1/practice`），需要实现 6 个接口：
  1. `GET /api/v1/practice/available-videos?courseId=`
  2. `POST /api/v1/practice/start`
  3. `POST /api/v1/practice/submit`
  4. `POST /api/v1/practice/chapter-exam`
  5. `GET /api/v1/practice/history?sessionType=`
  6. `GET /api/v1/practice/{practiceId}`
- **已建好的数据表**（运行 `scripts/init_db.py` 即可建表）：`practice_session`、`practice_question`、`practice_session_question`、`practice_answer`。
- **可直接复用的 `shared/`**：`LLMPort` / `FakeLLMAdapter`、`MbzClient`、`current_student`、`china_today_start_utc`、`ok()`、`AppException` 及错误码（`40010/40011/40012/40900/42900/50001`）。

## 4. 分阶段开发清单（TDD）

1. **Day 1（契约冻结）**：完善 `docs/contracts/ports.md` 与 `docs/contracts/api/practice.md`，经组长审核后冻结。
2. **Day 2（domain 纯函数与端口）**：实现 `self_practice/domain`（端口、枚举映射、时长校验、限额计算、字数统计、得分汇总）、`exam_paper_generation/domain`（题量规划、代码填空校验）、`exam_grading/domain`（不定项/代码填空确定性判分），全部补齐单测。
3. **Day 3（application 编排）**：注入 Fake 端口实现练习发起、题目复用、章节考试、提交判分、历史回顾的编排与单测。
4. **Day 4–5（infrastructure + interface）**：实现 SQLAlchemy 仓储、mbz 视频/已购课适配器、LLM 出题/主观批改适配器与提示词（`prompts/`），接通 6 个接口并通过冒烟测试。
5. **Day 5–7（前端与联调）**：等组员 5 前端骨架就绪后，用 `mock/practice.js` 写练习页与考试页，Day 6 起对接真实 API。
