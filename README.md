# lean-subagents

**Make subagents do the job well and keep their reports short — in Claude Code, Codex and Antigravity (agy).**

[中文说明](README.zh-CN.md)

When your main agent delegates, the subagent starts cold. It doesn't know your house rules, it happily `cat`s a 5,000-line log into its own context, and then pastes a wall of code back into yours. Every report it sends lands verbatim in the main agent's context window.

lean-subagents hooks into the moment a subagent starts and hands it one short set of working rules (~600 tokens):

- **Do the job well**: read the project rules first, stay in scope, verify your own work (screenshot UI changes), stop and report instead of guessing.
- **Save your own context**: grep before reading, truncate command output, never read whole logs or build output.
- **Report short**: at most 15 lines — result / files changed / verification / open questions. No code, no diffs, no logs; long details go to a file and you return the path.

Read-only subagents (Explore, Plan, web-fetch, research…) get an even shorter version focused on sourced, concise answers.

No model call, no extra latency: it is a local script that adds text.

## How it works

One set of rules, one small adapter per agent. Install it only where you want it.

| Agent | Hook used | Status |
|---|---|---|
| Claude Code | `SubagentStart` → `additionalContext` | ✅ verified live (2.1.350) |
| Antigravity CLI (`agy`) | `PreToolUse` on `invoke_subagent` → rules appended to the subagent's `Prompt` | ✅ verified live (1.5.20) |
| OpenAI Codex CLI | `SubagentStart` → `additionalContext` | ⚠️ built to the official hooks docs and unit-tested; not yet verified live — please run the check below and open an issue either way |

## Install

Requires macOS or Linux with `python3`. Pick the agents you want:

```bash
git clone https://github.com/yang1472/lean-subagents
cd lean-subagents
python3 install.py claude          # or: codex / agy / any combination / all
python3 install.py claude --lang en   # English rules (default: zh)
python3 install.py codex --dry-run    # preview the config change, write nothing
```

The installer copies the script to `~/.lean-subagents/`, then merges one hook into that agent's config. It backs up the config first (`*.bak-lean-subagents-<time>`), keeps every existing hook, and is safe to run twice.

| Agent | File changed |
|---|---|
| Claude Code | `~/.claude/settings.json` |
| Codex | `$CODEX_HOME/hooks.json` (default `~/.codex/hooks.json`) — then run `/hooks` in Codex and trust **lean-subagents** once |
| agy | `~/.gemini/config/hooks.json` |

Uninstall: `python3 install.py claude --uninstall`. `~/.lean-subagents/` is removed once no agent uses it.

## Check that it works

Start a new session and paste:

> Launch one subagent with exactly this task: "Don't use any tools. Is there a document titled 'Subagent rules' (or 子代理守则) in your instructions? If so, quote the first bullet under rule 9; otherwise answer NONE." Then print its reply verbatim.

You should get `Result: done / partly done / not done, one line` (or the Chinese equivalent).

## Customize

- **Per project**: put a `SUBAGENTS.md` in the project (or any parent folder). It is appended to the rules for every subagent started there: SSH hosts, folders not to touch, how to run tests, etc. Capped at 4,000 characters.
- **Your own rules**: put `zh.md` / `en.md` / `zh.readonly.md` / `en.readonly.md` in `~/.config/lean-subagents/` to replace the built-in ones.
- **Which subagents count as read-only**: set `LEAN_SUBAGENTS_READONLY` to a regex that must match the whole type name (default `(explore|explorer|plan|web-fetch|claude-code-guide|research(er)?|reader|search(er)?)`, case-insensitive; empty or invalid falls back to the default).
- **Preview** what a subagent will receive: `python3 ~/.lean-subagents/lean_subagents.py show [--readonly] [--lang en]`.

## Notes

- Fail-open: if the script errors, the hook prints nothing and the subagent starts normally.
- agy's docs say `decision` may be omitted; in CLI 1.5.20 an `overwrite` without `"decision": "allow"` is treated as a denial, so the adapter always sends it.
- agy 1.5.x sends flat `invoke_subagent` args (`Prompt`, `Role`, `TypeName`); the documented `Subagents[]` list is handled too.
- Tests: `python3 -m unittest discover -s tests`.

## License

MIT
