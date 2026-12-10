# 契约目录（docs/contracts/）

> Day 1 下午 5 点前冻结。冻结后，实现必须与契约逐字段一致；需要修改时走变更申请（`AGENTS.md` §4.3），由组长审核并更新后通知全员。

## 目录分工

| 文件 | 起草人 | 冻结后修改权限 |
|---|---|---|
| `docs/contracts/ports.md` | 组员 1 | 组长 |
| `docs/contracts/api/practice.md` | 组员 1 | 组长 |
| `docs/contracts/api/sales.md` | 组员 2 | 组长 |
| `docs/contracts/api/teaching.md` | 组员 3 | 组长 |
| `docs/contracts/api/analytics.md` | 组员 4 | 组长 |
| `docs/contracts/api/admin.md` | 组员 5 | 组长 |

## API 契约编写要求

每个接口必须包含：

1. **方法与路径**（如 `POST /api/v1/practice/start`）及鉴权要求（游客 / `X-Mbz-Token` / 管理员 JWT）。
2. **请求示例**：完整的 JSON 示例，所有外部 id 按字符串书写（D-26），字段用 camelCase（D-24）。
3. **成功响应示例**：统一包装 `{code: 0, message: "success", data: {...}, traceId: "..."}`（D-05）；SSE 接口按 `docs/architecture.md` §8.2 列出 `delta` / `done` / `error` 示例（D-29）。
4. **可能返回的错误码**：只使用 `docs/architecture.md` §9 中组长分配的错误码。
5. **与 SRS 的偏离说明**（如有，例如 D-31 最近活跃时间只取最近作答时间）。
