# Pull Request 草稿 — 组员1 契约 !8 审查必改项修正

> 源分支：`fix/self_practice-contracts` → 目标分支：`main`
> 独有提交：`5fbb9d4 fix(contracts): 修正 !8 审查必改项（时长/示例/降级/字段）`
> 建 PR 链接（Gitee 推送回显）：https://gitee.com/Jvench/mbz_agents/pull/new/Jvench:fix/self_practice-contracts...Jvench:main

## 标题

```
fix(contracts): 修正 !8 审查发现的契约必改项
```

## 正文

## 做了什么

按组长对 `!8` 的审查结论与晨间统一裁决，修正两份契约并清理越界文件，修完再进入 P2 开发。

## 改动文件（均在本人归属 / 组长明确指示范围）

| 文件 | 动作 |
| --- | --- |
| `docs/contracts/api/practice.md` | 时长下限 `4500→2700 秒`；`/start` 示例 `totalDurationSeconds 1055.83→3115.6`；补「过滤已学完视频」前置；`/chapter-exam` 补完整响应示例 + 先查每日限额前置；`/submit` LLM 不可用降级 `pending_review`（不再返回 50001）；阈值口径改 `get_settings().video_completed_progress_threshold` |
| `docs/contracts/ports.md` | `PracticeSession` 补 `submitted_at/total_score/full_score/pending_review_count`；`PracticeSummary` 补 `status`；`PracticeRepository` 补 `get_questions/get_answers`；代码填空 `is_correct = 答对空数==总空数`；§5 按组长拍板更新；§4.4 区分出题/批改两种 LLM 不可用场景 |
| `docs/progress/member1.md` | 记录本轮修复；移除对 `docs/team/member1.md` 的引用 |
| `docs/team/member1.md` | 删除（组长指示：越界且过时） |

## 关联裁决

D-08 / D-09 / D-10 / D-11 / D-13 / D-19 T1 / ACC-011 / ACC-013；组长 !8 审查结论、晨间统一回复。

## 契约

- [x] 涉及契约修改，组长已明确要求（本 PR 即为执行审查必改项）

## 测试

```text
Step                                     Status Detail
----                                     ------ ------
ruff check                               PASS
ruff format --check (changed files only) SKIP   no changed .py files
pytest (full suite)                      PASS   27 passed
lint-imports                             PASS   9 contracts kept, 0 broken.
frontend lint                            PASS   (0 errors, 1 warning: SvgIcon v-html, 组员5文件)
frontend build                           PASS   vite v6.4.6, built in 7.52s

CHECK PASSED
```

- 后端门禁在 rebase 到 `901cebc`（含组长 import-linter 修复）后重跑通过。
- 前端依赖已按新 lock 重装（`npm ci`，vite 6 / eslint 9）；`frontend lint` 的 1 条 warning 来自组员5的 `SvgIcon/index.vue`，非本 PR 改动。
- 无新增测试（本 PR 仅契约文档）。

## 需要审查人特别关注

1. `/submit` 语义变更：LLM 不可用从「返回 50001」改为「降级 `pending_review`，不返回 50001」——`50001` 现在仅属出题接口（`/start`、`/chapter-exam`）。前后端需按此口径对接。
2. 已 rebase 到最新 `main`（`901cebc`），无冲突、不落后。
