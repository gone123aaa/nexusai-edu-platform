# Git 协作手册（给组员看的操作步骤）

> 适用于 Windows + PowerShell + Gitee。所有命令都在项目根目录执行。
> 原则只有三条：**改自己的文件、分支要短、每天合并**。

## 0. 第一次准备（只做一次）

```powershell
git config --global user.name "你的名字"
git config --global user.email "你的 Gitee 邮箱"
git config --global core.autocrlf false      # 换行符交给仓库里的 .gitattributes 统一处理
git config --global pull.rebase true         # git pull 时默认用 rebase
git config --global rebase.autoStash true

git clone https://gitee.com/<组织>/mbz.git
cd mbz
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env                       # 然后按需填写自己的 key，.env 永远不要提交
.venv\Scripts\python.exe -m pytest -q        # 能跑通，说明环境没问题
```

## 1. 每天的标准流程

```powershell
# ① 开工前：同步 main
git switch main
git pull                                     # 已配置 pull.rebase，相当于 fetch + rebase

# ② 为今天的任务建一个分支（一个分支只做一件事）
git switch -c feat/self_practice-daily-quota

# ③ 写代码、写测试……然后小步提交
git add contexts/self_practice tests/self_practice
git commit -m "feat(self_practice): 每日出题限额校验"

# ④ 提 PR 前：先同步最新的 main，再跑检查
git fetch origin
git rebase origin/main
powershell -ExecutionPolicy Bypass -File scripts/check.ps1

# ⑤ 推送并在 Gitee 网页上创建 Pull Request（目标分支选 main）
git push -u origin feat/self_practice-daily-quota
# 如果 rebase 之后需要重新推送：
git push --force-with-lease
```

- `git add` 时**写明具体路径**，不要用 `git add .`。这样可以避免把 `.env`、数据库文件或别人的文件一起提交。
- 提交前用 `git status` 和 `git diff --staged` 看一眼：确认只改了自己归属范围内的文件（见 `docs/team/ownership.md`）。
- PR 描述按模板填写，并贴上 `check.ps1` 的输出。
- 合并后在本地清理分支：`git switch main; git pull; git branch -d <分支名>`。

## 2. 遇到冲突怎么办

rebase 时出现 `CONFLICT`：

```powershell
git status                                   # 列出冲突文件（both modified）
# 用 VS Code 打开冲突文件，逐块选择或手动合并 <<<<<<< ======= >>>>>>> 之间的内容
git add <解决好的文件>
git rebase --continue                        # 可能要重复多次
# 实在搞不定，就回到 rebase 开始前的状态，然后找组长：
git rebase --abort
```

- 冲突出现在**自己的文件**里：自己解决，解决完重新跑 `check.ps1`。
- 冲突出现在**别人的文件**里：说明有人越界修改了。先 `git rebase --abort`，再在群里找文件所有者或组长，不要直接选「保留我的」。
- `requirements.txt`、`package-lock.json` 这类文件出现冲突：不要手动合并，交给所有者重新生成。
- 不要用 `git reset --hard`、`git clean -fd` 或 `git push --force`（不带 `--with-lease`）来「解决」问题。

## 3. 让编程 agent 帮你时

- 第一句话就告诉 agent：「我是组员 N，负责 xxx 模块」。
- agent 要提交、推送或创建 PR 时会先征求你的同意；同意之前，先看一眼它改了哪些文件。
- agent 输出【变更申请】时，把它原样发到群里或发给对应的人，不要让 agent 自己去改别人的文件。

## 4. 组长的合并流程（每天 12:00 和晚会后各一次）

1. 在 Gitee 上按顺序检查待合并的 PR：**公共代码（shared/api）优先**，然后按提交时间先后。
2. 每个 PR 检查：
   - 改动的文件是否都在作者的归属范围内（看 Gitee 的「文件」标签页）；
   - 有没有贴 `check.ps1` 的通过输出；
   - 是否涉及契约变更（如果涉及，变更申请是否已经同意）；
   - 测试是否真实存在、是否在断言业务行为。
3. 在本地验证：
   ```powershell
   git fetch origin
   git switch -c review/<分支> origin/<分支>
   git rebase origin/main
   powershell -ExecutionPolicy Bypass -File scripts/check.ps1
   ```
4. 通过后在 Gitee 上选择 **「扁平化合并（Squash）」** 并删除源分支。如果 PR 已经落后于 main 或有冲突，退回给作者 rebase。
5. 每个合并窗口结束时，在 `main` 上再跑一次 `check.ps1`，确认 `main` 是绿的，然后在群里发一句「已合并 xx、yy，请大家 pull」。

## 5. Gitee 仓库设置清单（组长）

> 菜单名称以 Gitee 当前界面为准；个人版和企业版的设置项可能略有不同。

- [ ] 仓库设为私有，邀请 5 名组员为「开发者」。
- [ ] 「管理 → 保护分支」：把 `main` 设为保护分支，禁止任何人直接推送，合并必须经过 Pull Request。
- [ ] 「管理 → 代码审查」：审查人数至少 1 人，启用「扁平化合并」。
- [ ] 确认 `.gitee/PULL_REQUEST_TEMPLATE.md` 已生效（新建 PR 时会自动填入模板）。
- [ ] 建立里程碑 M1–M10，并用「任务」看板管理卡片：待办 → 进行中 → 待审查 → 完成。
