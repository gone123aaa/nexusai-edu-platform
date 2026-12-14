# 决策记录（decisions.md）

> 本文件只由**组长**维护。记录需求文档之间的冲突、技术选型和重要约定的最终裁决。
> 开发时以本文件中状态为「已确认」的条目为准。
> 状态说明：`已确认`（可以照着实现）、`待确认`（团队还在讨论；涉及的部分先别实现，或者先按「建议」做出可替换的实现）、`已废弃`。
> 修改流程：需要新增或修改决策时，先在群里提出 → 组长确认 → 组长修改本文件并通知全员。

缩写：**SRS** = 《码帮智 · 教育智能体平台需求规格说明书》；**规划** = 《分组项目规划》。

---

## 剩余问题一览（2026-12-11 第 6 次更新）

所有决策与待办项均已确认：

| # | 事项 | 所在条目 | 负责 |
|---|---|---|---|
| T1 | ~~用测试账号观看 Transformer 视频并确认 `progress` 取值范围和阈值~~ **已确认（2026-12-11）**：实测 `progress` 为 `0–100` 百分制浮点（看完实测 `89.0–99.0`），统一阈值 `VIDEO_COMPLETED_PROGRESS_THRESHOLD=80.0` | D-19 | — |
| T2 | ~~课件 Markdown~~ 已完成：`data/docs/transformer.md`（由 `courseDocument` 整理，PDF 有防盗链无法下载） | D-28 | — |
| T3 | ~~起草 `docs/architecture.md`~~ 已完成初稿，待组长审核 | D-25 | 组长审核 |
| T4 | ~~学情画像「最近活跃时间」口径~~ 已确认，见 D-31 | D-31 | — |

---

## 一、已确认

### D-00 规划与 SRS 冲突时，按规划执行（已确认，2026-12-10）

- 《分组项目规划》和 SRS 有冲突时，**以规划为准**；规划没有写到的地方，仍然按 SRS 执行。
- 组长在本文件中明确确认过的内容，优先于两份文档（例如 D-08 的时长范围、D-10 的题量规则采用了 SRS 的口径）。

### D-01 前端技术栈改为 Vue 3（已确认）

- **结论**：Vite + Vue 3 + Element Plus + Pinia + Vue Router 4 + Axios + ECharts（与规划一致）。
- **背景**：现有 `frontend/` 是组长自己的门户界面，基于 vue-admin-template（Vue 2 + Element UI + Vuex + vue-cli）。它的价值在于**界面设计和素材**。
- **迁移要求**：
  1. 迁移前，先对旧版每个页面（首页、所有课程、我的课程、个人中心、登录、404）在 1440×900 和 390×844 两种尺寸下截图，存到 `docs/ui-baseline/`，作为**视觉基准**。
  2. 原样复用 `src/assets/`、`src/styles/`（变量、主题 `yuejiao-theme.scss`、mixin）、`src/icons/`；组件逐个改写成 Vue 3 `<script setup>` 写法，Element UI 换成 Element Plus 对应组件。
  3. 验收标准：新旧页面截图逐一对比，布局、颜色、字号、间距保持一致。逻辑测试看不出视觉差异，必须用浏览器截图核对。
- **负责人**：组员 5（前端工程骨架）。

### D-02 前端目录名为 `frontend/`（已确认）

- 已从 `fronted/` 改名为 `frontend/`。
- 组员 5 在 Day 1 把旧工程整体移到 `frontend-legacy/`（只读，不参与构建），在 `frontend/` 新建 Vite 工程，迁移验收后删除 `frontend-legacy/`。`node_modules/`、`dist/` 一律不进仓库。

### D-03 代码托管用 Gitee（已确认）

- `main` 分支设为**保护分支**：禁止直接推送，只能通过 Pull Request 合并，至少 1 人审查通过。
- Gitee 的 CI（Gitee Go）可能需要付费或额度，**不作为强制依赖**。每个人提 PR 前必须在本地跑 `scripts/check.ps1`，并把输出贴到 PR 描述里；组长合并前在本地再跑一次。
- PR 模板放在 `.gitee/PULL_REQUEST_TEMPLATE.md`；审查人按 `docs/team/ownership.md` 的归属表手动指派。

### D-04 依赖检查工具用 import-linter（已确认）

- SRS 写的是 ArchUnit（Java 工具）；按规划使用 import-linter，契约写在 `pyproject.toml` 里。

### D-05 统一响应结构（已确认）

- 按规划：所有接口统一返回 `{code, message, data, traceId}`，SRS §15 的示例视为 `data` 字段的内容。成功时 `code = 0`；基础错误码见规划 §3（`BAD_REQUEST=40000`、`UNAUTHORIZED=40100`、`FORBIDDEN=40300`、`NOT_FOUND=40400`、`INTERNAL=50000`、`LLM_UNAVAILABLE=50001`）。
- 新增业务错误码（例如「每日限额已用完」「所选时长不在范围内」「外部系统登录已过期」）由组长统一分配，各模块不自行定义数值。
- SSE 流式接口（D-29）的事件格式单独约定，不使用这层包装。
- 前端同时会调用**外部课程系统**（成功标志是 `code == 20000` 或 `success == true`），两套结构不同，见 D-07。

### D-06 自主练习与章节考试接口（已确认）

- 按规划的路径（规划 §3、§4）：

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/api/v1/practice/available-videos?courseId=` | 某课程下当前学员已学完的视频（含标题、时长） |
| POST | `/api/v1/practice/start` | 发起练习并出题 |
| POST | `/api/v1/practice/submit` | 提交作答并判分 |
| POST | `/api/v1/practice/chapter-exam` | 发起章节考试并出题（固定 20/5/1/1） |
| GET | `/api/v1/practice/history?sessionType=` | 练习 / 考试记录列表（`sessionType` 取 `practice` / `chapter_exam`，缺省返回全部） |
| GET | `/api/v1/practice/{practiceId}` | 单次练习或考试的回顾详情 |

- **出题内容由后端读取**（按规划「视频内容直读」）：前端只传 `courseId` 和 `videoIds`；后端用学员的外部 token 调用视频接口，读取视频的 `courseDocument`、`summary`、`duration`、`progress`（D-19、D-30）。前端**不上传**课程内容，这一点不同于 SRS FR-012 / §15.1.3，也避免了前端篡改出题内容。
- 学员身份由后端从外部 token 解析（D-07），所以接口不再需要 `studentId` 参数。
- 请求和响应的具体字段由组员 1 在 `docs/contracts/api/practice.md` 中起草，Day 1 冻结。题目结构、作答格式、判分结果字段沿用 SRS §15 的示例。

### D-08 自主练习的时长范围：45–120 分钟（已确认）

- **规则**：勾选视频的累计时长（视频接口的 `duration` 字段，单位秒）必须在 **45–120 分钟**之间（含边界）才能出题；不在范围内就拒绝，并提示已选时长和差额（SRS FR-011、§11.4）。不做分级准入和软提示。
- **谁来校验**：前端勾选时即时计算并拦截；后端按同样规则再校验一次（`self_practice/domain` 的纯函数），因为时长取自后端读到的视频数据，以后端为准。上下限写成配置，不硬编码。
- 参考数据：Transformer 模块 8 个视频合计 88.2 分钟，单个视频 6.7–17.2 分钟。
- 校验顺序：每日限额 → 时长范围 → 调用 LLM。被拒绝的请求不占用每日次数。

### D-09 题目复用（已确认）

- 按规划：「已有题复用 + 新视频出题」。发起练习时，先从所选视频已有的可用题目（`status = active`）中按题型取题并打乱顺序；数量不够的部分再调用出题 Agent 生成，新题入库，供以后复用。
- 后台下架（`deprecated`）的题目不再被复用，历史练习记录不受影响（FR-027）。
- 每种题型的目标数量由 D-10、D-11 决定，复用和新生成的题合计要正好等于目标数量。
- 章节考试规划没有写复用，按 SRS FR-037：**每次重新出题**。

### D-10 出题依据与题量规则（已确认）

- **出题依据**：
  - 自主练习：用所选视频的 `courseDocument`（视频讲解内容）。
  - 章节考试：用该课程全部视频的 `summary`（知识点摘要），按「视频标题 + 摘要」逐节拼接，跳过空摘要（SRS §8.7、FR-037）。**不使用** `courseDocument`。所有视频的 `summary` 都为空时，返回「该课程暂无可考内容」（FR-036）。
  - 这两个字段是**知识点的整理**，是出题的依据，而不是只能从中摘抽题目的原文（组长确认）。大模型可以围绕这些知识点自行构造题干、场景和代码，但每道题必须考查上下文中的知识点，不引入与之无关的主题；参考答案必须正确。
- **自主练习的题量**（采用 SRS FR-014 / FR-016，不采用规划中按视频时长计算的方式）：把所选视频的 `courseDocument` 合并，按**清洗后的总字数**确定基础题量：

| 合并后总字数 | 不定项 | 论述 | 场景分析 |
|---|---|---|---|
| < 1500 | 10 | 3 | 1 |
| 1500–4000 | 12 | 4 | 1 |
| > 4000 | 15 | 5 | 1 |

- 场景分析固定 1 道（SRS FR-015）；代码填空从不定项名额中划出，见 D-11。映射表做成配置（SRS §13.3）。
- 「字数」统一用一个 domain 纯函数计算（去掉空白后的字符数），出题和测试都用这个函数。
- 参考数据：Transformer 8 个视频的 `courseDocument` 合计约 5650 字，单个视频 290–1272 字。
- **章节考试的题量**固定：20 道不定项 + 5 道论述 + 1 道代码填空 + 1 道场景分析（规划 `plan_chapter_exam_counts`，SRS FR-037）。

### D-11 代码填空由大模型生成（已确认）

- **由大模型依据知识点生成**（组长确认，取代规划的 `blank_code` 和 SRS FR-015 / FR-037 中「从原代码确定性挖空」的做法）：大模型围绕上下文中的知识点编写一段代码，用 `___(N)___` 按编号挖空，并给出每个空的参考答案和解析。**不要求上下文中有代码块**，所以 Transformer 模块的练习和考试都会出代码填空题。
- **数量**：自主练习中约占**总题量**的 30%，向下取整且至少 1 道，名额**从不定项中扣除**，论述和场景分析数量不变。例：总字数 1500–4000 字时，总题量 12 + 4 + 1 = 17 → 代码填空 5 道、不定项 7 道、论述 4 道、场景分析 1 道。章节考试固定 1 道。
- **确定性兜底仍然保留**：
  1. 大模型输出用 Pydantic schema 校验：代码中的空位编号必须从 1 连续编号，并且和答案个数一一对应。
  2. 代码是 Python 时，把参考答案填回后用 `ast.parse` 做语法检查，确保参考答案至少能拼出合法的代码。
  3. 校验失败就重试一次，仍然失败则丢弃该题并记录日志（ACC-012）。
  4. 判分仍然是确定性的：逐空和参考答案比对，按答对的空位比例给分（规划 `exam_grading`）。比对前的规范化规则（去掉首尾空白、是否忽略引号风格等）由组员 1 在端口契约中写明。
- **已知风险**：答案由大模型给出，可能存在「写法不同但同样正确」的情况，而精确比对会把它判错。缓解办法：prompt 要求挖空位置选择答案唯一的标识符或表达式；把代码填空的判分一致性纳入出题评估集（AGENTS.md §9.2）。

### D-12 课程、章节、视频的层级（已确认）

- **实测**（附录 A）：外部系统的层级是 **课程 → 章节 → 视频**。视频数据中带 `courseId` 和 `chapterId`；「第五模块：Transformer 热身赛」只有 1 个章节（`1949536597392482305`），共 8 个视频。
- **结论**：按规划，章节考试**按课程**发起（「选课程聚合视频摘要出题」），学情的掌握度趋势和薄弱点也**按课程**统计，展示课程标题。`chapterId` 作为视频的属性照实保存，章节考试请求中的 `chapterId` 为可选字段。

### D-13 题型枚举（已确认，2026-12-10 修订）

- 存储层（SRS §14.2.4）使用 `multi_choice / short_answer / scenario / code_fill`；前端（FR-013）使用 `indefinite / essay / scenario / code`。
- **唯一定义位置**：`shared/common/constants/question_types.py`（提供 `QuestionType`、`OBJECTIVE_QUESTION_TYPES`、`SUBJECTIVE_QUESTION_TYPES`、`FRONTEND_QUESTION_TYPE`、`STORAGE_QUESTION_TYPE`、`to_frontend_question_type`）。
- 各模块（`self_practice`、出题、批改、`learning_analytics`、`admin_console`）统一从 `shared` 导入，不再各写字符串；`self_practice/domain/ports.py` 可保留 re-export。这样既保持单一来源，又不破坏「叶子上下文互不导入」的 `import-linter` 契约（属于与 D-15 相同的 Shared Kernel 有意偏离）。

### D-14 后台管理（已确认）

- 按规划：后台管理**选做**，由组员 5 端到端负责；范围是「鉴权 + 课程 / 题目 / 线索 CRUD + 会话查看 + 知识库运维 + 监控配置」。
- 优先级：第一期（FR-025 ~ 029）→ 第二期（FR-030 ~ 032）→ 第三期（FR-033 ~ 035）。前一期没完成不开始下一期。
- **形态**：按规划做成**独立的管理端 SPA**，在同一个 Vite 工程里用多入口实现：门户用 `index.html`，管理端用 `admin.html`，代码放在 `frontend/src/admin/`，拥有自己的路由、布局和登录页。
- 管理端账号用本项目自己的 JWT 鉴权（FR-025），与学员的外部账号是两套体系；初始管理员账号通过种子数据提供。
- 课程管理（FR-026）的数据来源：课程和视频以外部系统为准，后台只读展示；本系统只保存自己的数据（题目、线索、会话等）。

### D-15 业务表模型的位置（已确认）

- 按规划：业务表模型放在 `shared/infrastructure/db/models/` 下，但**按负责人拆成多个文件**（`practice.py`、`sales.py`、`teaching.py`、`analytics.py`、`admin.py`），由 `__init__.py` 统一导入。这是对 SRS §6.5.3「shared 不放业务语义」的有意偏离，在 `architecture.md` 中注明。
- 课程、视频、进度的数据实时从外部接口读取（D-19），不再需要规划中的同步缓存表 `sync_cache.py`。如果以后为了性能需要缓存，由组长另行决定。

### D-16 数据库迁移策略（已确认）

- 开发期统一使用 SQLite，启动时执行 `Base.metadata.create_all` 建表，**组员不写 Alembic 迁移**。Day 8 切换 MySQL 时，由组长一人生成基线迁移。
- 开发期如果表结构变了，删掉本地 SQLite 文件重建即可。

### D-17 开发期是否调用真实 LLM（已确认）

- 本地手动联调时是否调用真实 DeepSeek、用谁的 key，**每个人自己决定**；key 只放在自己的 `.env` 里，不提交。
- 不受本条影响的硬性规则（见 AGENTS.md §9）：自动化测试一律使用 `FakeLLMAdapter`，不依赖真实模型和网络。

### D-18 向量库和嵌入模型（已确认，2026-12-10 修订）

- 嵌入能力通过 `shared` 里的工厂函数提供，支持 `bge_m3`、`dashscope`（规划已有），另加测试用的 `fake`（确定性向量），默认 `fake`。只有组员 2（营销 FAQ）和组员 3（答疑 RAG）需要真实模型。
- **向量检索实现**：开发期允许营销 FAQ 与答疑 RAG 使用「`EmbeddingsPort` + 本地 JSON 向量索引 + 余弦相似度」作为默认可运行实现，不强制在 Windows 本机安装 Milvus Lite（避免 Windows 缺少预编译包阻塞开发）；检索仍须通过各自上下文的端口（`FaqRetrieverPort` / `KnowledgeRetrieverPort`）解耦，Milvus Lite 保留为可选适配器。

### D-19 课程、视频、学习进度数据来源（已确认）

- **实测**（附录 A 第 10 条）：`POST /eduvod/video/getFrontVideoList/{courseId}/{page}/{limit}` 需要学员登录 token，返回该课程下的视频列表，每个视频包含：`id`、`title`、`sort`、`duration`（秒）、`courseId`、`chapterId`、`courseDocument`（视频讲解内容）、`summary`（知识点摘要）、`progress`（当前学员的学习进度）、`docTitle` / `docUrl`（课件 PDF）。
- **结论**：
  1. 本项目后端**实时调用**这个接口读取视频数据，不做同步，也不再需要手工编写种子数据：自主练习用 `courseDocument` 出题，章节考试用 `summary` 出题，学情用 `progress` 统计完成情况。
  2. **先只做「第五模块：Transformer 热身赛」**（课程 id `1947866074820304898`，8 个视频，测试账号已购买）。
  3. 「已学完」由 `progress` 判定，阈值统一通过配置 `VIDEO_COMPLETED_PROGRESS_THRESHOLD` 读取（默认 `80.0`，百分制 `0–100`，`progress >= threshold` 视为已学完）。自主练习时视频的 `courseDocument` 为空，该视频不出题并提示教研补录（ACC-011）；章节考试时跳过 `summary` 为空的视频（FR-036）。
  4. 不采用规划中的锚点切片（`start_sentence` / `end_sentence`）：内容已经按视频存在 `courseDocument` 里。
  5. 接口里能拿到的字段直接使用，不自己另造数据。时长一律用视频的 `duration` 字段（**单位秒**，带小数，如 `431.019`），展示时再换算成分钟。
- **R2（已于 2026-12-11 实测闭环）**：测试账号看完 Transformer 8 个视频后，实测 `progress` 为 `0–100` 百分制浮点数，取值在 `89.0–99.0`（播放器末尾不会精确上报 `100.0`）。最终确定 `VIDEO_COMPLETED_PROGRESS_THRESHOLD = 80.0`（`progress >= 80.0` 判定为已学完）。代码里仍不加「把所有视频当作已学完」的开关。

### D-20 营销模块的分类树与外部课程接口（已确认）

- 按规划：「走码帮智外部课程接口 + **内置兜底分类树**」。老师不提供 `getAllSubject`，内置分类树就是唯一的分类数据来源。
- **实测**（2026-12-10，用浏览器查看 mbz-edu.cn 课程页，未登录）：网站对访客展示 **4 个一级分类、11 个二级分类**，与前端现有的 `SUBJECT_TREE` **完全一致**：
  - 人工智能：大模型应用开发岗、大模型算法开发岗、大模型公共知识（暂无课程）
  - 前端开发：JavaScript、jquery
  - 后端开发：Java基础、JavaEE、框架技术、操作系统与架构设计、实战项目
  - 数据库开发：数据库与JDBC
- 上一版提到的「第 5 个一级分类」在网站上**并不显示**，它下面的 3 门课（「每章作业详解」「Mybatis-plus 技术精讲」「JavaEE 项目（孙老师版本）」）在课程详情页的分类路径也是空的。另外，「第十一模块：LangChain 与 Agent 全栈实战」「AI 全栈班」只挂在「人工智能」下，没有可显示的二级分类。这 5 门课的分类名称无法确定。
- **结论**：
  1. 分类树按网站展示的 4 个一级分类、11 个二级分类维护为 `data/seed/subjects.json`（组员 2 负责），作为全项目唯一来源。营销后端新增免登录只读接口 `GET /api/v1/sales/subjects` 返回分类树；前端门户课程页（组员 5）改为调该接口，不再单独维护 `subjects.js`。全部 4 个一级分类都对访客展示（SRS FR-001）。
  2. 课程列表适配器调用真实的 `getFrontCourseList`（不需要登录）。`lessonNum`、`price` 不进入 LLM 上下文（FR-002 不展示课时和价格）；`description` 先去掉 HTML 标签。
  3. VIP 报到实现为「写日志 + 线索表打标记」的适配器（会员信息里有 `isVip` 字段，但没有提供报到接口）。
  4. 测试一律注入 Fake，不连真实网络；真实接口测试加 `@pytest.mark.live` 标记。
  5. 这 5 门没有有效二级分类的课程**不参与分类引导推荐**（与网站一致，组长确认）。用户直接点名询问时，可以按课程名回答。

### D-21 开发环境（已确认）

- Python 3.11；每人在项目根目录建自己的 `.venv`（已加入 `.gitignore`），用 `pip install -r requirements.txt` 安装依赖；Node 18+。
- 端口约定：**后端 `8008`**，前端开发服务器 `5173`。

### D-22 v1 明确不做的内容（已确认）

- 「换一批」重新生成、随机抽题、题目去重、考试评价独立（SRS §18）；分级准入（D-08 已改为 45–120 分钟单一范围）。注意：「题目复用」按规划纳入本次范围（D-09）。
- `orchestrator/` 意图路由层（SRS §6.5.1 已注明预留、本次不实现）。
- 与外部系统的数据同步（D-19 改为实时调用接口）。
- ECS 上线和 HTTPS：规划标为选做，组长视 Day 7 检查点的进度决定。

### D-23 依赖注入的装配点（已确认）

- 每个上下文的装配点固定为 `contexts/<ctx>/interface/dependencies.py`。**唯一的例外**：`self_practice/interface/dependencies.py` 可以导入 `exam_paper_generation.infrastructure` 和 `exam_grading.infrastructure` 的适配器（三者同属组员 1）。`self_practice` 的 domain 和 application 层仍然禁止导入生产者，由 import-linter 契约强制。

### D-24 JSON 字段命名与时间格式（已确认）

- 接口 JSON 字段一律用 camelCase（与 SRS 一致）；Python 代码一律用 snake_case。在 Pydantic schema 上配置 `alias_generator=to_camel` 和 `populate_by_name=True` 完成转换。
- 数据库存 UTC 时间；接口返回带时区的 ISO 8601 字符串；「每日限额」的日期边界统一用 `shared` 提供的 `china_today_start_utc()` 计算。

### D-25 技术设计文档由 AI 起草（已确认）

- 规划提到的《系统技术设计说明书》和架构文档不在 `docs/` 中。由 AI 起草 `docs/architecture.md`（目录结构、分层、端口签名、依赖规则、表结构归属、外部接口适配），组长审核后生效。

### D-26 外部系统的 id 一律转为字符串（已确认）

- `studentId`、`courseId`、`chapterId`、`videoId`、`subjectId` 在**所有层**都按字符串处理：Pydantic 用 `str`，数据库用 `String(32)`，契约示例中也写成字符串；前端不对 id 做 `Number()` / `parseInt()` 转换。
- 实现要点：视频接口返回的 `id` 是 19 位的 JSON 数字，由后端的 mbz 客户端（D-30）在读取时统一转成字符串，再返回给前端。

### D-27 外部会员信息的展示与隐私边界（已确认）

- 按组长确认：会员信息**需要在前端展示**。按现有门户的做法，个人中心展示头像、昵称、VIP 状态、手机号、账号 id、各时段学习时长等。
- 仍然要遵守的边界：
  1. `password`、`openid` 永远不展示，也不存入前端 store。
  2. 完整的 `userInfo` 不打印到控制台，不写入日志。
  3. 本项目后端如果调用 `getMemberInfo`（D-07），只保留 `id`、`nickname`、`isVip`，其余字段丢弃，不入库、不记日志。
  4. 后台管理端展示线索手机号时仍要脱敏（SRS §12.3、FR-028）。

### D-28 课件 Markdown 和 FAQ 自行准备（已确认）

- **课件 Markdown 用在哪里**：答疑 RAG（组员 3，FR-008）和后台课件文档管理（组员 5，FR-030 / 031，选做）。**与出题无关**，出题依据见 D-10。
- **课件来源**（组长确认）：视频数据里的课件 PDF（`docUrl`）设置了防盗链，只能从 mbz-edu.cn 网站内访问，直接下载会被拒绝，因此**不使用 PDF**。由 AI 把 8 个视频的 `courseDocument` 整理成 `data/docs/transformer.md`（已完成，2026-12-10）：一个视频对应一个二级标题，每节标明来源视频和 videoId；只合并断行、删除图片标注和重复段落、还原表格、修正明显错别字，不补充原文没有的知识点。此后由组员 3 维护。这样答疑和出题用的是同一份知识口径。
- **FAQ**：营销 FAQ 由组员 2 编写，放在 `data/faq/faq.md`，覆盖常见的报名 / 学习问题，Day 3 前完成。内容是我们自己编的，**不写真实价格和就业承诺**。

### D-29 对话接口流式输出（已确认）

- 按组长确认：营销对话 `POST /api/v1/sales/chat` 和答疑 `POST /api/v1/teaching/ask` **最终必须流式输出**（SSE，基于 `LLMPort.stream()`）。
- 要求：
  1. SSE 的事件格式（增量文本 `delta`、结束事件 `done`、错误事件 `error`）在 Day 1 写入契约并冻结；营销和答疑使用同一套事件帧格式，前端只写一个流式解析器（组员 2 负责的公共聊天组件）。营销的 `done` 事件允许包含可选的 `sources`（默认 `[]`）和 `subjectOptions`（多轮分类候选项）。营销与答疑的 `sources` 统一采用「公共字段（`title` / `snippet` / `score`）+ 模块扩展字段（营销 `faqId`；答疑 `docName` / `headingPath` / `chunkId` / `videoId`）」：`title` 必填、非空、≤ 60 字符（答疑取 `headingPath` 最后一级、缺省用 `docName` 兜底；营销取 FAQ 小节标题），详见 `architecture.md` §8.2。
  2. 开发顺序可以先在 application 层跑通一次性结果，再接流式输出，但对外交付的接口必须是流式的。
  3. 每轮对话结束后，完整的用户问题和完整的助手回答各写入一条会话记录（不是每个分片写一条）。
  4. 测试必须覆盖不同的字节切分位置：CRLF 跨读取、中文多字节被切开、截断、错误事件（AGENTS.md §9.1）。前端处理流式响应时不使用 axios 默认的 JSON 解析，改用 `fetch` + 流读取。

---

## 二、外部系统对接（已确认）

### D-07 前端、外部课程系统、本项目后端三者如何对接（已确认）

- **已实测确认的事实**（附录 A）：登录返回 `data.token`，前端存入 cookie `gj_token`；之后调用需要登录的接口时，在请求头 `token` 中携带；成功响应为 `{success: true, code: 20000, message, data}`；会员 id 在 `data.userInfo.id`。
- **规则**：
  1. 前端保留两个独立的 axios 实例：`src/utils/request/mbz.js`（外部系统，判断成功用 `20000/success`，请求头带 `token`）和 `src/utils/request/api.js`（本项目，判断成功用 `code == 0`，`/api` 代理到本地 `8008` 端口）。两者的拦截器互不影响。
  2. FR-010「已购课程列表」直接由前端调用 `getUsersCourseList` 获取，本项目后端不重复提供。
  3. 需要学员身份的本项目接口（练习、考试、学情、答疑），前端在请求头 `X-Mbz-Token` 中携带外部 token。后端只用它调用 mbz-edu.cn，**不入库、不写日志、不返回给前端**。
  4. 后端调用 `getMemberInfo` 自己解析出 `studentId`，不信任前端传入的 studentId。同一 token 的解析结果在进程内缓存几分钟，避免每次请求都调外部接口。
  5. 外部接口返回登录过期（实测为 `code = 20081`，「登陆凭证过期，请重新登录」）时，本项目返回统一的未授权错误，前端跳转登录页。
  6. 营销对话面向游客，不需要 token。

### D-30 外部课程系统客户端放在 `shared`（已确认）

- **问题**：自主练习（视频内容、时长、进度）、学情分析（课程列表、视频进度）、营销（课程列表）、答疑（解析学员身份）都要调用 mbz-edu.cn。各写一套会把登录过期处理、超时、成功码判断重复好几遍，而且容易不一致。
- **结论**：
  1. 在 `shared/infrastructure/external/mbz_client.py` 提供一个**纯技术的** HTTP 客户端（组长负责）：基础地址取自配置、请求头加 `token`、判断 `20000`、把登录过期转换成统一异常、设置超时、大整数 id 转字符串。它不包含任何业务概念，符合 SRS §6.5.3 的 shared 准入标准。
  2. 每个上下文在自己的 `domain/ports.py` 里定义需要的端口（例如 `self_practice` 的 `VideoContentPort`、`learning_analytics` 的 `StudyProgressPort`），由自己的 infrastructure 适配器调用这个客户端，再转换成自己的领域对象。
  3. 测试注入 Fake 端口；客户端本身用录制的脱敏响应样例做单测，真实调用的测试加 `@pytest.mark.live` 标记。

### D-31 学情画像「最近活跃时间」只取最近作答时间（已确认，2026-12-10）

- **背景**：SRS FR-022 要求「最近活跃时间」取「最近完成视频时间」与「最近作答时间」的较晚者，但实测外部视频接口只返回学习进度 `progress`，没有完成时间字段。
- **结论**：v1 的「最近活跃时间」**只取最近作答时间**（无作答记录时为 `null`），并在学情 API 契约中注明这一偏离。

### D-32 后台线索管理展示完整联系方式，不脱敏手机号（已确认，2026-12-11）

- **背景**：原规则要求后台展示手机号脱敏，但营销线索的核心业务用途是供已鉴权的销售/管理员直接联系回访学员；脱敏后无法拨打或添加微信，线索失去业务价值。
- **结论**：
  1. `GET /api/v1/admin/leads` 与 `PATCH /api/v1/admin/leads/{leadId}/follow` 面向已鉴权的 `admin` / `sales` 角色**直接返回完整 `contactValue`**（不做手机号脱敏）。
  2. 权限与日志安全红线不变：仅 `admin` / `sales` 角色可访问线索接口（`teacher` 与未登录用户返回 `40300` / `40100`）；后端日志中依然严禁记录完整手机号或微信号。

### D-33 营销助手与智能助教短期记忆与追问规范（已确认，2026-12-11）

- **背景**：当前两个对话 Agent 均只把单轮当前问题送入检索与生成，访客/学员追问（「它和刚才说的有什么区别」「第一门课适合零基础吗」「再举个例子」）时无法理解上下文，且代词问句易导致向量检索掉下阈值。
- **结论**：
  1. **不改已冻结的 API 契约与表结构**：继续复用前端传入的 `conversationId`。
  2. **统一短期记忆窗口**：每个会话保留最近 **4–6 轮**（8–12 条 `user/assistant` 消息），单条截断 ≤ 500 字、总历史 ≤ 2000 字，TTL 默认 2 小时；缓存统一走 `shared/infrastructure/memory/port.py` 的 `MemoryPort`（JSON 可序列化结构）。
  3. **智能助教（组员 3）**：从 `ConversationLogRepository`（或 `MemoryPort` 缓存）拉取最近对话历史；**非首轮追问先执行轻量 Query Rewrite（`temperature=0`）补全指代再做向量检索**，首轮跳过改写；改写异常时降级使用原问句；生成阶段将历史窗口拼入 `_build_messages()`，仍严格遵守「只依据课件片段回答、不编造」。
  4. **营销助手（组员 2）**：扩展 `ConversationState`，新增双边 `recent_turns`（含 `user + assistant`）与 `last_courses`（上一轮推荐课摘要）；意图分类、FAQ 追问改写与 `LlmReplyGenerator` 均注入近期对话窗口，仍严格遵守「只依据 `ChatFacts`、不编造价格与承诺」。

### D-34 上线并发中间件选型：一期引入 Redis，暂不上 RabbitMQ（已确认，2026-12-11）

- **背景**：上线后多账号并发提问与 AI 出题（35–60 秒）需要解决多 Worker 状态共享与防重入问题，评估是否引入 Redis 与 RabbitMQ。
- **结论**：
  1. **一期引入 Redis 7**：`shared/infrastructure/memory/` 提供 `RedisMemoryStore` 实现 `MemoryPort`，通过配置 `MEMORY_BACKEND=in_memory|redis` 与 `REDIS_URL` 切换（开发与自动化测试默认 `in_memory`）。统一承载多 Worker 共享的短期记忆、学员身份缓存与后续出题防重锁。
  2. **一期不引入 RabbitMQ**：单台 ECS 上 RabbitMQ 内存与运维成本过高；一期通过 **MySQL 8 + Redis 7 + uvicorn 多 Worker + Nginx（`proxy_read_timeout 180s`、`proxy_buffering off`）** 应对并发。
  3. **二期演进预留**：若后续出现高并发考试排队需求，复用已有 Redis 配合轻量异步队列（如 ARQ）将出题接口演进为异步任务轮询，不另增重型 MQ。

### D-35 生产部署目标变更为腾讯云轻量应用服务器 Ubuntu 4C4G（已确认，2026-12-11）

- **背景**：项目组最终部署主机调整为腾讯云轻量应用服务器（广州，Ubuntu，4 核 4GB 内存，40GB 系统盘），并要求线上继续使用本地 BGE-M3 ONNX 向量模型。
- **结论**：
  1. **部署形态**：采用 `docker-compose.yml` 编排 4 容器（`nginx` + `backend` + `mysql:8.0` + `redis:7-alpine`），数据库由 `alembic` 基线迁移自动建表。
  2. **4C4G 内存与模型约束**：MySQL 8 通过 `deploy/mysql/my.cnf` 限制 `innodb_buffer_pool_size=256M`、`performance_schema=OFF`（`mem_limit: 512m`）；Redis 限制 `maxmemory 128mb`（`mem_limit: 192m`）；后端 `UVICORN_WORKERS=2`（`mem_limit: 2600m`）并只读挂载宿主机 `models/bge-m3`；宿主机开启 4GB Swap 兜底。
  3. **Marker PDF 转换不打入 Linux 生产镜像**：生产管理台日常支持直接上传 Markdown 入库，PDF 转换在本地 Windows 完成后上传 Markdown（避免 4C4G 内存与 40GB 磁盘超载）。

### D-36 站内学习时长统计与个人中心口径（已确认，2026-12-12）

- **背景**：个人中心原展示外部 `mbz-edu.cn` `getMemberInfo` 返回的 `dayStudyTime` / `weekStudyTime` / `monthStudyTime` / `quarterStudyTime`，不计入本项目站内视频播放、自主练习与章节考试，导致登录有次数而学习时长恒为 0；且 `video_play_progress` 仅存最新断点位置，无法反推累计观看时长。
- **结论**：
  1. **新增日聚合表 `study_time_daily`**（`shared/infrastructure/db/models/analytics.py`，`UniqueConstraint(student_id, stat_date)`），按中国时区自然日记录站内视频有效观看秒数；同步提供 Alembic 增量迁移 `a7e3c5b19d4f`。
  2. **练习/考试时长读取时实时汇总，提交时不跨上下文写表**：由 `learning_analytics` 在读取汇总接口时实时查询 `practice_session`（`status = 'submitted'`、`session_type IN ('practice', 'chapter_exam')`，单次封顶 120 分钟、按中国时区提交日归日），保持 `self_practice` 与 `learning_analytics` 上下文解耦。
  3. **冻结两条新接口**（写入 `docs/contracts/api/analytics.md` §11）：`POST /api/v1/analytics/study-time/heartbeat` 与 `GET /api/v1/analytics/study-summary`，后端由组员 4 实现；前端 `learn/index.vue`（每 15 秒播放心跳）与 `ucenter/index.vue`（独立拉取并展示今日/本周/本月/本季学习时长，累计登录仍取外部 `loginTimes`）由组长侧完成接入。

### D-37 FR-033 后台学情与练习看板统计口径（已确认，2026-12-14）

- **背景**：后台第三期需提供面向管理员与教研的学员学情对比、练习记录与作答明细查看能力（FR-033），但后台无学员外部 token 且需严格遵守「叶子上下文互相独立」契约。
- **结论**：
  1. 后台学情看板（`GET /api/v1/admin/analytics/*`，权限 `admin` / `teacher`，`sales` 返回 `40300`）**只读本地 `practice_session` / `practice_answer` / `practice_question`**，不查询外部课程/视频进度。
  2. 仅 `status = 'submitted'` 的会话计入学情汇总；正确率仅统计 `grade_status = 'graded'` 且 `is_correct` 非空的作答（`pending_review` 不计错，ACC-013）；正确率与得分率均值按 `0–1` 保留 4 位小数，无样本返回 `null`。
  3. `admin_console` 不导入 `learning_analytics`，统计纯函数独立维护在 `contexts/admin_console/domain/analytics_rules.py`，与学情侧口径保持一致。

### D-38 FR-034 后台运行配置动态修改与持久化覆写方案（已确认，2026-12-14）

- **背景**：FR-034 需允许超级管理员在后台在线修改业务运行参数并即时生效且重启不丢失，但生产 Docker 通过 `env_file: .env.prod` 注入环境变量，直接写 `.env` 会被进程 `os.environ` 覆盖、重建容器丢失且存在误触密钥的风险。
- **结论**：
  1. **严格 13 项非敏感业务参数白名单**（`LLM_PROVIDER`、`EMBEDDING_PROVIDER`、`TEACHING_TOP_K`、`TEACHING_SCORE_THRESHOLD`、`SALES_FAQ_SCORE_THRESHOLD`、`PRACTICE_MIN_MINUTES`、`PRACTICE_MAX_MINUTES`、`PRACTICE_DAILY_LIMIT`、`EXAM_DAILY_LIMIT`、`VIDEO_COMPLETED_PROGRESS_THRESHOLD`、`GENERATION_TIMEOUT_SECONDS`、`PDF_CHUNK_SIZE`、`PDF_CHUNK_OVERLAP`），密钥类（`API_KEY` / `SECRET` / 密码 / `DATABASE_URL`）永不进 UI、永不读取或写回。
  2. **本地与生产统一覆写文件**：`PUT /api/v1/admin/config` 仅原子写回持久化目录下的 `storage/runtime_config.env`（生产挂载卷 `/opt/mbz/storage`，不触碰 `.env` / `.env.prod`），同步更新白名单 `os.environ[KEY]` 并调用 `get_settings.cache_clear()` 即时生效；不改各业务上下文装配点。
  3. **重启持久化优先级**：`shared/infrastructure/config.py` 在 `get_settings()` 加载配置前调用 `apply_runtime_config_overrides()`，仅对 13 项白名单 key 生效（优先级：`Settings(...)` 显式参数 > `storage/runtime_config.env` > 初始 `os.environ` / `.env.prod` / `.env` > 默认值）；自动化 `pytest` 运行时自动隔离本地覆写文件。
  4. 配置变更审计复用 `admin_task` 表（`task_type = 'config_change'`），不新建审计表。

### D-39 FR-035 系统监控与 LLM Token 按日按模型聚合落库方案（已确认，2026-12-14）

- **背景**：FR-035 需在后台仅对 `admin` 展示系统健康状态、任务列表及近期 LLM Token 用量与调用次数，而此前 `shared/infrastructure/llm/` 未将 `LLMResult` 的 token 用量持久化。
- **结论**：
  1. **新增聚合表 `llm_usage`**（`shared/infrastructure/db/models/llm_usage.py`，Alembic 增量迁移 `c4e8a9f21b3d`），以 `UniqueConstraint(model, date)` 为唯一键按「模型名 + 中国时区自然日（`YYYY-MM-DD`）」累加 `prompt_tokens`、`completion_tokens`、`call_count`；`id` 使用 `BigInteger().with_variant(Integer, "sqlite")` 兼容 MySQL 与 SQLite 自增。
  2. **统一落库出口**：在 `shared/infrastructure/llm/factory.py` 为真实 `DeepSeekAdapter` 与 `UniversalLLMAdapter` 注入非阻塞 `usage_recorder`（`chat` 与 `stream` 均记录，流式开启 `stream_usage / include_usage`；`FakeLLMAdapter` 不落库；写库异常仅记 warning 绝不阻塞主业务）。
  3. 健康检查覆盖 `backend` / DB / 教学索引 / 营销索引 / 知识库目录（`ok / error / missing`，仅展示不告警）；任务列表合并 `job.json` 与 `admin_task`；全部监控接口仅 `admin` 可访问，`llm_usage` 未建表时返回 `connected: false`。

---

## 附录 A　外部课程系统接口实测（2026-12-10）

> 依据：老师提供的《接口清单.xlsx》（7 条接口说明，涉及 5 个不同地址），以及组长补充的视频列表接口。由组长使用测试账号实际调用，原始响应包含个人信息，**不入库**。测试账号的密码不写进仓库，需要时找组长要。
> 老师已明确：**不会再提供其他接口**。
> 基础地址：`https://www.mbz-edu.cn`；成功响应统一为 `{"success": true, "code": 20000, "message": "成功", "data": ...}`；登录过期为 `{"success": false, "code": 20081, "message": "登陆凭证过期，请重新登录"}`。

| # | 方法与路径 | 是否需要登录 | 请求 | 关键返回字段 |
|---|---|---|---|---|
| 1 | `POST /educenter/member/login` | 否 | `{"mobile": "...", "password": "..."}` | `data.token`（约 220 字符的 JWT），前端存入 cookie `gj_token` |
| 2 | `GET /educenter/member/loginCredentials` | 请求头 `token` | — | `data: {}`，用于判断是否已登录 |
| 3 | `GET /educenter/member/getMemberInfo` | 请求头 `token` | — | `data.userInfo`：`id`、`nickname`、`avatar`、`isVip`、`mobile`、`password`、`openid`、`dayStudyTime` / `weekStudyTime` / `monthStudyTime` / `quarterStudyTime` 及排名等（展示与隐私要求见 D-27） |
| 4–6 | `POST /eduservice/coursefront/getFrontCourseList/{page}/{limit}/undefined` | 否 | `{}` 查全部；`{"subjectParentId": "<一级>", "subjectId": ""}` 查一级分类下的课程；`subjectId` 填二级分类 id 则按二级分类过滤 | 分页：`current`、`total`、`pages`、`size`、`hasNext`；`items[]`：`id`、`title`、`subjectParentId`、`subjectId`、`description`（HTML）、`cover`、`duration`（秒）、`lessonNum`、`price`、`courseDocument`（课程层面全部为 null）、`status` |
| 9 | `POST /eduservice/coursefront/getUsersCourseList/{page}/{limit}` | 请求头 `token` | `{}` | 与课程列表的字段相同；测试账号已购 1 门课：「第五模块：Transformer 热身赛」（`1947866074820304898`） |
| 10 | `POST /eduvod/video/getFrontVideoList/{courseId}/{page}/{limit}`（GET 返回 405） | 请求头 `token` | `{}` | 分页字段同上，另有 `courseId`；`items[]`：`id`（19 位 JSON 数字，按 D-26 转字符串）、`title`、`sort`、`duration`（**单位秒**，带小数）、`courseId`、`chapterId`、`courseDocument`（视频讲解内容，自主练习出题依据）、`summary`（知识点摘要，固定结构：课程简介 / 核心知识点 / 学习目标；章节考试出题依据）、`progress`（浮点数）、`docTitle` / `docUrl`（课件 PDF，可能为 null）、`status`、`isFree`、`videoSourceId`、`videoOriginalName`、`playCount` |

**Transformer 模块实测数据**（课程 `1947866074820304898`，章节 `1949536597392482305`）：

| 序号 | 视频标题 | duration（秒） | 约合分钟 | courseDocument 字数 | summary 字数 |
|---|---|---|---|---|---|
| 1 | seq2seq模型架构 | 431.019 | 7.2 | 647 | 356 |
| 2 | Transformer训练原理(获取输入流程) | 624.811 | 10.4 | 650 | 379 |
| 3 | Transformer训练原理(目标) | 400.807 | 6.7 | 408 | 315 |
| 4 | Transformer训练原理(Encoder与Decoder) | 830.763 | 13.8 | 774 | 398 |
| 5 | Transformer训练原理(注意力机制原理) | 674.688 | 11.2 | 662 | 424 |
| 6 | Transformer训练原理(多头注意力机制) | 720.384 | 12.0 | 1272 | 318 |
| 7 | Transformer训练原理(编码器端流程) | 580.054 | 9.7 | 290 | 338 |
| 8 | Transformer训练原理(解码器端流程) | 1030.490 | 17.2 | 947 | 380 |
| | **合计** | **5293.016** | **88.2** | **5650** | **2908** |

- 测试账号 2026-12-11 看完 8 个视频后实测 `progress` 为 `0–100` 百分制浮点数，取值 `89.0 / 92.0 / 93.0 / 97.0 / 98.0 / 99.0`（见 D-19 R2，阈值定为 `80.0`）。
- 只有第 1 个视频带课件 PDF（「05_Transformer（第1部分）」）。

**课程分类实测**：接口返回的 38 门课程分布在 5 个 `subjectParentId`、15 个 `subjectId` 下；网站对访客展示的是 4 个一级分类、11 个二级分类（见 D-20），有 5 门课程不在可展示的分类中。
