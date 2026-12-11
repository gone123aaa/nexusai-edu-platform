# admin_console 模块说明（README）

> 本文件是后台管理模块的文件索引。新增文件必须在下表补一行；重读文件前先查这里。
> 负责人：组员 5。归属外的文件只读，不修改。

## 模块职责

为后台管理端（`admin.html`）提供鉴权与只读管理接口（FR-025 ~ FR-029）：管理员登录与角色菜单、课程只读列表、题目列表/详情/上下架、线索列表/跟进、会话列表/详情。采用 DDD 四层 + Ports & Adapters；角色与会话来源隔离、手机号脱敏、错误码严格取自 `shared`，统一 `ok()` 响应。**本模块不含 LLM 调用，无 LLM 评估项。**

## 文件清单

| 文件路径 | 作用 | 主要函数/类 |
| --- | --- | --- |
| `contexts/admin_console/__init__.py` | 上下文包标记 | — |
| `contexts/admin_console/domain/models.py` | 领域模型与枚举：角色、会话来源、跟进/题目状态、身份、凭证、课程/题目/线索/会话、分页 | `AdminRole`、`ConversationSource`、`FollowStatus`、`QuestionStatus`、`AdminIdentity`、`AdminCredential`、`CourseItem`、`QuestionItem`、`QuestionDetail`、`LeadItem`、`ConversationItem`、`MessageItem`、`ConversationDetail`、`Page` |
| `contexts/admin_console/domain/rules.py` | 纯函数：角色→菜单、角色→会话来源白名单、来源访问判定、身份构造（单一真源） | `menus_for_role`、`allowed_sources_for_role`、`can_access_source`、`to_identity`、`ALL_MENUS` |
| `contexts/admin_console/domain/ports.py` | 端口契约（6 个 Protocol）：管理员/题目/线索/会话仓储、密码哈希、签发 token、课程目录 | `AdminUserRepository`、`PasswordHasher`、`TokenIssuer`、`CourseCatalog`、`QuestionRepository`、`LeadRepository`、`ConversationRepository` |
| `contexts/admin_console/application/services.py` | 五个用例编排：登录、课程列表、题目列表/详情/上下架、线索列表/跟进、会话列表/详情；题型/状态/跟进状态校验与领域→JSON 转换 | `AdminAuthService`、`AdminCourseService`、`AdminQuestionService`、`AdminLeadService`、`AdminConversationService`、`_validate_question_type` |
| `contexts/admin_console/infrastructure/auth_adapter.py` | bcrypt 密码哈希 + HS256 JWT 签发/解析 | `BcryptPasswordHasher`、`JwtTokenIssuer` |
| `contexts/admin_console/infrastructure/course_adapter.py` | 课程目录适配器：经 `MbzClient` 只读调外部课程列表，`price` 保持数字（D-14） | `MbzCourseCatalogAdapter`、`_to_course_item` |
| `contexts/admin_console/infrastructure/repositories.py` | SQLAlchemy 仓储：管理员凭证、题目、线索、会话；手机号 `mask_phone` 脱敏、`sources` JSON 原样透传、id 转字符串、时间 ISO 化 | `SqlAdminUserRepository`、`SqlQuestionRepository`、`SqlLeadRepository`、`SqlConversationRepository` |
| `contexts/admin_console/interface/schemas.py` | 对外 camelCase 请求模型（Pydantic） | `LoginRequest`、`CourseListQuery`、`QuestionListQuery`、`QuestionStatusRequest`、`LeadListQuery`、`LeadFollowRequest`、`ConversationListQuery` |
| `contexts/admin_console/interface/dependencies.py` | 唯一装配点：JWT secret / 密码哈希 / token 签发、五个 service 工厂、claims 解析、`require_roles` 守卫 | `get_jwt_secret`、`get_token_issuer`、`get_auth_service`、`get_current_claims`、`require_roles` |
| `contexts/admin_console/interface/routes.py` | FR-025~029 共 10 个接口，前缀 `/api/v1/admin` | `login`、`me`、`list_courses`、`list_questions`、`get_question`、`update_question_status`、`list_leads`、`update_lead_follow`、`list_conversations`、`get_conversation` |
| `tests/admin_console/conftest.py` | 测试夹具：临时 SQLite 注入三角色种子账号（明文 Admin@123456 / Teacher@123456 / Sales@123456 运行时 bcrypt） | — |
| `tests/admin_console/test_domain_rules.py` | domain 角色菜单 / 来源隔离纯函数单测 | — |
| `tests/admin_console/test_services.py` | 应用服务编排测试（Fake 端口） | — |
| `tests/admin_console/test_repositories.py` | 仓储集成测试（临时 SQLite）：脱敏、来源隔离、字段映射 | — |
| `tests/admin_console/test_api.py` | API 端到端：三角色登录、越权矩阵、10 接口 | — |
| `data/seed/admin_users.json` | 初始管理员种子（组长归属，bcrypt 哈希不含明文）：admin / teacher / sales | — |
| `docs/contracts/api/admin.md` | 后台 API 契约（已冻结 2026-12-10） | — |
| `frontend/src/admin/` | 后台前端（组员 5）：独立鉴权、角色菜单、五个业务页，接入真实 API | — |
| `docs/progress/member5.md` | 本人进度、阶段 1–4、迁移验收、端到端实测记录 | — |
| `contexts/admin_console/README.md` | 本索引 | — |

## 分层与依赖

- `domain` 不导入 FastAPI / SQLAlchemy / bcrypt / JWT SDK / application / interface；只依赖标准库与 `shared`。
- 题型校验复用 `shared.common.constants.question_types.QuestionType`（D-13），不手写题型字符串。
- application 只依赖 domain 端口，不感知框架与存储；infrastructure 实现端口；interface 负责 schema、依赖装配与角色守卫。
- `interface/dependencies.py` 是唯一装配点：只在这里同时导入 application 与本上下文 infrastructure。
- 错误码取自 `shared.common.exception.codes`；越权 `40300`、登录失效 `40100`。

## 角色与权限矩阵（FR-025 / FR-029）

| 角色 | 可见菜单 | 可访问会话来源 |
| --- | --- | --- |
| `admin` | courses / questions / leads / conversations | sales + teaching |
| `teacher` | courses / questions / conversations | teaching |
| `sales` | leads / conversations | sales |

菜单以后端 `/auth/me` 下发的 `menus` 为准，前端按角色矩阵兜底；后端 `require_roles` + `can_access_source` 双重拦截越权。

## 接口

所有接口前缀 `/api/v1/admin`，请求头 `Authorization: Bearer <JWT>`，响应 `code === 0`：

- `POST /auth/login`：登录，返回 token + user（含 menus）。
- `GET /auth/me`：当前用户身份与菜单。
- `GET /courses`：课程只读列表（keyword / 分页）。
- `GET /questions`、`GET /questions/{id}`、`PATCH /questions/{id}/status`：题目列表 / 详情 / 上下架。
- `GET /leads`、`PATCH /leads/{id}/follow`：线索列表（手机号脱敏）/ 跟进更新。
- `GET /conversations`、`GET /conversations/{id}`：会话列表 / 详情（按角色隔离来源，`sources` 原样透传）。

详细字段见 `docs/contracts/api/admin.md`。

## 本地种子账号

运行库需先用 `data/seed/admin_users.json` 导入种子（仓库无正式导入脚本；`scripts/init_db.py` 只建表）：

| 账号 | 密码 | 角色 |
| --- | --- | --- |
| admin | Admin@123456 | admin |
| teacher | Teacher@123456 | teacher |
| sales | Sales@123456 | sales |

## 评估

**无 LLM 评估项**：本模块不调用大模型，全部逻辑为确定性鉴权与 CRUD，无需评估集 / runner / 基线。验证以单元测试与 API 端到端测试为准（见下）。

## 验证

```bash
PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest tests/admin_console -q
.venv/Scripts/lint-imports.exe
.venv/Scripts/ruff.exe check contexts/admin_console tests/admin_console
powershell -ExecutionPolicy Bypass -File scripts/check.ps1
```

全量门禁基线：pytest 267 passed、lint-imports 9 kept、前端 lint/build PASS。后台端到端浏览器实测见 `docs/progress/member5.md` §10。
