#!/usr/bin/env python3
"""lean-subagents: give every subagent the same short working rules.

Hook entry points (read hook JSON on stdin, print hook JSON on stdout):
  lean_subagents.py hook claude [--lang zh|en]   Claude Code  SubagentStart
  lean_subagents.py hook codex  [--lang zh|en]   Codex        SubagentStart
  lean_subagents.py hook agy    [--lang zh|en]   Antigravity  PreToolUse on invoke_subagent

Preview what a subagent will receive:
  lean_subagents.py show [--lang zh|en] [--readonly] [--cwd DIR]

Fail-open by design: on any error the hook prints nothing and exits 0,
so a broken install never blocks a subagent.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MARKER = '<!-- lean-subagents -->'
USER_DIR = os.path.join(os.path.expanduser('~'), '.config', 'lean-subagents')
PROJECT_FILE = 'SUBAGENTS.md'
PROJECT_LIMIT = 4000
# Subagent types that only read/research get the short read-only rules.
DEFAULT_READONLY = r'(explore|explorer|plan|web-fetch|claude-code-guide|research(er)?|reader|search(er)?)'


def _readonly_re():
    pat = os.environ.get('LEAN_SUBAGENTS_READONLY', '').strip() or DEFAULT_READONLY
    try:
        return re.compile(pat, re.I)
    except re.error:
        return re.compile(DEFAULT_READONLY, re.I)


def is_readonly(kind):
    return bool(_readonly_re().fullmatch(str(kind or '').strip()))


def _read(path):
    try:
        with open(path, encoding='utf-8') as f:
            return f.read().strip()
    except OSError:
        return None


def rules_text(lang='zh', readonly=False):
    name = f'{lang}.readonly.md' if readonly else f'{lang}.md'
    return (_read(os.path.join(USER_DIR, name))
            or _read(os.path.join(HERE, 'rules', name))
            or _read(os.path.join(HERE, 'rules', 'en.readonly.md' if readonly else 'en.md'))
            or '')


def project_notes(cwd):
    """Nearest SUBAGENTS.md from cwd upwards (stops at $HOME and filesystem root)."""
    if not cwd:
        return None, None
    home = os.path.realpath(os.path.expanduser('~'))
    d = os.path.realpath(cwd)
    while True:
        p = os.path.join(d, PROJECT_FILE)
        if os.path.isfile(p):
            t = _read(p) or ''
            if len(t) > PROJECT_LIMIT:
                t = t[:PROJECT_LIMIT] + f'\n…(truncated, read {p} for the rest)'
            return p, t
        parent = os.path.dirname(d)
        if d == home or parent == d:
            return None, None
        d = parent


def build(lang='zh', readonly=False, cwd=None):
    parts = [MARKER, rules_text(lang, readonly)]
    path, notes = project_notes(cwd)
    if notes:
        head = '## 本项目须知' if lang == 'zh' else '## Project notes'
        parts.append(f'{head}（{path}）\n\n{notes}' if lang == 'zh' else f'{head} ({path})\n\n{notes}')
    return '\n\n'.join(p for p in parts if p)


def _debug(event, out):
    log = os.environ.get('LEAN_SUBAGENTS_DEBUG_LOG')
    if log:
        with open(log, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'in': event, 'out': out}, ensure_ascii=False) + '\n')


# ---------------------------------------------------------------- adapters

def hook_subagent_start(event, lang, event_name='SubagentStart'):
    """Claude Code and Codex: SubagentStart -> additionalContext."""
    agent_type = str(event.get('agent_type') or '')
    text = build(lang, is_readonly(agent_type), event.get('cwd'))
    return {'hookSpecificOutput': {'hookEventName': event_name, 'additionalContext': text}}


def hook_agy(event, lang):
    """Antigravity: PreToolUse on invoke_subagent -> append rules to each subagent Prompt.

    agy CLI 1.5.x sends flat args {Prompt, Role, TypeName}; the docs describe a
    Subagents[] list. Both are handled. An explicit "decision": "allow" is required:
    without it agy 1.5.20 treats the overwrite as a denial.
    """
    call = event.get('toolCall') or {}
    if call.get('name') != 'invoke_subagent':
        return None
    args = call.get('args') or {}
    ws = event.get('workspacePaths')
    cwd = event.get('cwd') or (ws if isinstance(ws, str) else (ws or [None])[0])

    def patch(spec):
        prompt = spec.get('Prompt')
        if not isinstance(prompt, str) or MARKER in prompt:
            return spec, False
        kind = str(spec.get('TypeName') or spec.get('Role') or '')
        new = dict(spec)
        new['Prompt'] = prompt.rstrip() + '\n\n' + build(lang, is_readonly(kind), cwd)
        return new, True

    if isinstance(args.get('Subagents'), list):
        specs, changed = [], False
        for s in args['Subagents']:
            if isinstance(s, dict):
                s, c = patch(s)
                changed |= c
            specs.append(s)
        return {'decision': 'allow', 'overwrite': {'Subagents': specs}} if changed else None
    if isinstance(args.get('Prompt'), str):
        new, changed = patch(args)
        return {'decision': 'allow', 'overwrite': {'Prompt': new['Prompt']}} if changed else None
    return None


def run_hook(target, lang):
    raw = sys.stdin.read()
    event = json.loads(raw) if raw.strip() else {}
    if target == 'claude':
        out = hook_subagent_start(event, lang)
    elif target == 'codex':
        out = hook_subagent_start(event, lang)
    elif target == 'agy':
        out = hook_agy(event, lang)
    else:
        raise SystemExit(f'unknown target {target}')
    _debug(event, out)
    if out:
        sys.stdout.write(json.dumps(out, ensure_ascii=False))


def main(argv):
    lang = 'zh'
    if '--lang' in argv:
        lang = argv[argv.index('--lang') + 1]
    if len(argv) >= 2 and argv[0] == 'hook':
        try:
            run_hook(argv[1], lang)
        except Exception as e:  # fail open
            try:
                _debug({'error': repr(e)}, None)
            except Exception:
                pass
        return 0
    if argv and argv[0] == 'show':
        cwd = argv[argv.index('--cwd') + 1] if '--cwd' in argv else os.getcwd()
        print(build(lang, '--readonly' in argv, cwd))
        return 0
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
