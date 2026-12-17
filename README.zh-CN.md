# lean-subagents

**让子代理把活干好、汇报写短：支持 Claude Code、Codex 和 Antigravity（agy）。**

[English](README.md)

总控派活时，子代理是从零开始的：它不知道你的规矩，会把几千行的日志整份读进自己的上下文，最后再把一大段代码贴回给总控。子代理的汇报会原样进入总控的上下文。

lean-subagents 在子代理启动的那一刻，塞给它一份简短的工作守则（约 600 token）：

- **把活干好**：先读项目规则，不越界，改完自己验证（改了界面就截图看），拿不准就停下汇报，不要猜。
- **省自己的上下文**：先 grep 再读，命令输出要截断，不整份读日志和构建产物。
- **汇报要短**：不超过 15 行，依次写结果、改了哪些文件、验证情况、待决事项。不贴代码、diff 和日志；细节写进文件，只给路径。

只读类子代理（Explore、Plan、web-fetch、research 等）拿到的是更短的版本，重点是「结论在前、注明出处」。

不调用模型，不增加延迟，就是一个往子代理上下文里加文字的本地脚本。

## 原理

同一份守则，每个 agent 一个小适配层，想给哪个 agent 装就装哪个。

| Agent | 用到的 hook | 状态 |
|---|---|---|
| Claude Code | `SubagentStart` → `additionalContext` | ✅ 已实机验证（2.1.350） |
| Antigravity CLI（`agy`） | `PreToolUse` 拦截 `invoke_subagent`，把守则接到子代理的 `Prompt` 后面 | ✅ 已实机验证（1.5.20） |
| OpenAI Codex CLI | `SubagentStart` → `additionalContext` | ⚠️ 按官方 hooks 文档实现，单元测试已覆盖，尚未实机验证。欢迎跑一下下面的自测，结果发 issue |

## 安装

需要 macOS 或 Linux，并装有 `python3`。只装你要的那几个：

```bash
git clone https://github.com/yang1472/lean-subagents
cd lean-subagents
python3 install.py claude            # 也可以 codex / agy / 任意组合 / all
python3 install.py claude --lang en  # 英文守则（默认中文 zh）
python3 install.py codex --dry-run   # 只预览会怎么改配置，不写入
```

安装器会把脚本复制到 `~/.lean-subagents/`，再往对应 agent 的配置里合并一个 hook。写入前会先备份配置（`*.bak-lean-subagents-<时间>`），已有的 hook 都保留，重复执行也不会重复添加。

| Agent | 改动的文件 |
|---|---|
| Claude Code | `~/.claude/settings.json` |
| Codex | `$CODEX_HOME/hooks.json`（默认 `~/.codex/hooks.json`）。装完要在 Codex 里执行一次 `/hooks`，信任 **lean-subagents** |
| agy | `~/.gemini/config/hooks.json` |

卸载：`python3 install.py claude --uninstall`。所有 agent 都卸载后，`~/.lean-subagents/` 会自动删除。

## 自测是否生效

新开一个会话，粘贴：

> 启动 1 个子代理，给它的任务原文是：『不要使用任何工具。你收到的指示里有没有一份标题为「子代理守则」的文档？如果有，原样写出它第 9 条下的第一个小点；没有就只回答 NONE。』拿到回复后原样输出。

应该看到 `结果：做成 / 部分做成 / 没做成，一句话`。

## 自定义

- **按项目补充**：在项目目录（或任意上级目录）放一个 `SUBAGENTS.md`，在那里启动的每个子代理都会收到。适合写 SSH 地址、不许碰的目录、怎么跑测试等。上限 4000 字。
- **换成自己的守则**：在 `~/.config/lean-subagents/` 放 `zh.md`、`en.md`、`zh.readonly.md`、`en.readonly.md`，会替换内置版本。
- **哪些子代理算只读**：用环境变量 `LEAN_SUBAGENTS_READONLY` 设置正则，须匹配完整的类型名，默认值是 `(explore|explorer|plan|web-fetch|claude-code-guide|research(er)?|reader|search(er)?)`，不区分大小写；设为空或写错时退回默认值。
- **预览子代理会收到什么**：`python3 ~/.lean-subagents/lean_subagents.py show [--readonly] [--lang en]`。

## 说明

- 出错时放行：脚本出错的话，hook 什么也不输出，子代理照常启动。
- agy 文档说 `decision` 可以省略，但 CLI 1.5.20 实测中，只返回 `overwrite`、不带 `"decision": "allow"` 会被当成拒绝，所以适配层总是带上它。
- agy 1.5.x 实际发出的 `invoke_subagent` 参数是平铺的 `Prompt`、`Role`、`TypeName`；文档里写的 `Subagents[]` 列表也一并支持。
- 测试：`python3 -m unittest discover -s tests`。

## 许可证

MIT
