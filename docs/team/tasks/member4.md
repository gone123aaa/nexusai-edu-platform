# 组员 4 任务清单：学情分析（learning_analytics）+ 学情看板

> 本文件只描述**你**的任务边界，防止编程 Agent 误做其他人的模块或改到别人的文件。
> 通用规则以 `AGENTS.md` 和 `docs/decisions.md` 为准。

## 1. 你的负责范围

- **后端**：`contexts/learning_analytics/`（四层，只读消费侧）
- **前端**：学情看板页（`frontend/src/views/analytics/`、`frontend/src/api/analytics.*`、`frontend/src/router/modules/analytics.*`、`frontend/mock/analytics.*`，使用 ECharts）
- **测试与评估**：`tests/learning_analytics/`、`eval/datasets/learning_analytics/`（薄弱点一句话归因质量与降级兜底）
- **个人文档**：`docs/progress/member4.md`、`docs/lessons/learning_analytics.md`、`contexts/learning_analytics/README.md`

**不要修改**：`api/`、`shared/`、`contexts/self_practice/`（只读消费其数据表，不得导入其代码），以及其他组员的文件。

## 2. 你的需求与决策依据

- **功能需求**：`FR-022`（学习画像）、`FR-023`（掌握度趋势）、`FR-024`（薄弱点归因）
- **必须遵守的裁决**（见 `docs/decisions.md`）：
  - **D-12**：掌握度趋势和薄弱点统一按 **`courseId`（课程）** 统计，展示课程标题。
  - **D-19 / D-30**：已购课程列表和视频学习进度通过 `MbzClient` 实时调用 `getUsersCourseList` 和 `getFrontVideoList` 获取（用当前学员的 `X-Mbz-Token`）。
  - **D-31**：「最近活跃时间」**只取最近作答时间**（外部接口无视频完成时间字段），无作答记录时返回 `null`，并在 API 契约中注明。
  - **D-07**：接口通过 `current_student` 校验身份，路径中的 `studentId` 必须等于当前学员，否则抛 `ForbiddenError`（`40300`）。
  - **统计口径（SRS FR-022 ~ 024 + architecture.md §5.6）**：
    - 仅统计已提交的 `practice` 与 `chapter_exam` 会话；
    - 整体正确率 = 答对数 / 已判分数（**排除 `pending_review`**），无数据时返回 `null`；
    - 主观题均分仅统计论述/场景题已评分项；
    - 掌握度趋势按 `courseId` × 中国时区自然日聚合，按日期升序；
    - 薄弱点取正确率 `< 60%` 的课程，按正确率升序取前 3，调 LLM 生成一句话归因；**LLM 失败时使用确定性兜底话术**（如「课程「X」正确率 Y%，建议回看对应视频并加强练习」），不让整个看板报错。

## 3. 你的接口与已就绪资源

- **已预注册路由**：`contexts/learning_analytics/interface/routes.py`（前缀 `/api/v1/analytics`），核心接口：`GET /api/v1/analytics/student/{studentId}`。
- **可只读查询的数据表**（已建好，运行 `scripts/init_db.py`）：`practice_session`、`practice_answer`、`practice_question`。
- **可直接复用的 `shared/`**：`LLMPort` / `FakeLLMAdapter`、`MbzClient`、`current_student`、`CHINA_TZ`、`ok()`、`AppException`。

## 4. 分阶段开发清单（TDD）

1. **Day 1（契约冻结）**：起草 `docs/contracts/api/analytics.md`（含画像、趋势、薄弱点三块 JSON 示例及 D-31 说明）并冻结。
2. **Day 2（domain 纯函数）**：实现画像聚合、趋势聚合、薄弱点筛选与兜底话术生成纯函数，覆盖空数据 / `pending_review` / 跨时区边界单测。
3. **Day 3（application）**：实现学情分析服务编排（组合进度端口 + 只读仓储 + LLM 归因 + 失败降级），注入 Fake 测全路径。
4. **Day 4–5（infrastructure + interface）**：实现只读 SQLAlchemy 仓储、mbz 进度适配器、LLM 归因适配器与路由（含越权 40300 测试）。
5. **Day 5–7（前端与联调）**：等组员 5 前端骨架就绪后，用 `mock/analytics.js` 写学情看板（画像卡片 + ECharts 折线图 + 薄弱点列表），Day 6 起对接真实 API。
