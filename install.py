#!/usr/bin/env python3
"""Install / uninstall lean-subagents for one agent at a time.

  python3 install.py claude            # Claude Code
  python3 install.py codex             # OpenAI Codex CLI
  python3 install.py agy               # Google Antigravity CLI
  python3 install.py claude codex --lang en
  python3 install.py agy --uninstall
  python3 install.py codex --dry-run   # show what would change, write nothing

Options:
  --lang zh|en   language of the rules (default zh)
  --uninstall    remove the hook from that agent's config
  --dry-run      print the new config instead of writing it
  --home DIR     treat DIR as the home directory (for testing)

What it touches (a timestamped .bak copy is made before any write):
  claude  ~/.claude/settings.json        hooks.SubagentStart
  codex   $CODEX_HOME/hooks.json         hooks.SubagentStart   (CODEX_HOME defaults to ~/.codex)
  agy     ~/.gemini/config/hooks.json    "lean-subagents" -> PreToolUse(invoke_subagent)
Scripts are copied to ~/.lean-subagents/, so the cloned repo can be deleted afterwards.
"""
import json
import os
import shutil
import sys
import time

REPO = os.path.dirname(os.path.abspath(__file__))
TAG = 'lean_subagents.py'
TARGETS = ('claude', 'codex', 'agy')


def paths(home):
    codex_home = os.environ.get('CODEX_HOME') if home == os.path.expanduser('~') else None
    return {
        'app': os.path.join(home, '.lean-subagents'),
        'claude': os.path.join(home, '.claude', 'settings.json'),
        'codex': os.path.join(codex_home or os.path.join(home, '.codex'), 'hooks.json'),
        'agy': os.path.join(home, '.gemini', 'config', 'hooks.json'),
    }


def command(app, target, lang):
    return f'python3 "{os.path.join(app, TAG)}" hook {target} --lang {lang}'


def load(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as f:
        text = f.read()
    if not text.strip():
        return {}
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise SystemExit(f'✗ {path} is not valid JSON ({e}); fix it first, nothing was changed.')
    if not isinstance(data, dict):
        raise SystemExit(f'✗ {path} should contain a JSON object, found {type(data).__name__}; nothing was changed.')
    return data


def save(path, data, dry):
    text = json.dumps(data, ensure_ascii=False, indent=2) + '\n'
    if dry:
        print(f'--- {path} (dry run, not written)\n{text}')
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        shutil.copy2(path, f'{path}.bak-lean-subagents-{time.strftime("%Y%m%d-%H%M%S")}')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def _strip_ours(groups):
    """Remove our handlers from a list of {matcher, hooks:[...]} groups; drop groups left empty."""
    out = []
    for g in groups or []:
        if not isinstance(g, dict):
            out.append(g)
            continue
        hs = [h for h in g.get('hooks', []) if TAG not in str(h.get('command', ''))]
        if hs:
            out.append({**g, 'hooks': hs})
        elif not g.get('hooks'):
            out.append(g)
    return out


def patch_subagent_start(cfg, cmd, remove, path=''):
    """Claude Code settings.json and Codex hooks.json share this shape."""
    hooks = cfg.setdefault('hooks', {})
    if not isinstance(hooks, dict) or not isinstance(hooks.get('SubagentStart', []), list):
        raise SystemExit(f'✗ {path}: "hooks" / "hooks.SubagentStart" has an unexpected shape '
                         '(expected an object / a list); fix it first, nothing was changed.')
    groups = _strip_ours(hooks.get('SubagentStart'))
    if not remove:
        groups.append({'hooks': [{'type': 'command', 'command': cmd, 'timeout': 10}]})
    if groups:
        hooks['SubagentStart'] = groups
    else:
        hooks.pop('SubagentStart', None)
    if not hooks:
        cfg.pop('hooks', None)
    return cfg


def patch_agy(cfg, cmd, remove):
    cfg.pop('lean-subagents', None)
    if not remove:
        cfg['lean-subagents'] = {'PreToolUse': [{
            'matcher': 'invoke_subagent',
            'hooks': [{'type': 'command', 'command': cmd, 'timeout': 10}],
        }]}
    return cfg


def installed_anywhere(p):
    for t in TARGETS:
        try:
            if TAG in json.dumps(load(p[t])):
                return True
        except SystemExit:
            return True
    return False


def copy_app(app, dry):
    if dry:
        print(f'--- would copy {TAG} and rules/ to {app}')
        return
    os.makedirs(app, exist_ok=True)
    shutil.copy2(os.path.join(REPO, TAG), os.path.join(app, TAG))
    rules = os.path.join(app, 'rules')
    if os.path.isdir(rules):
        shutil.rmtree(rules)
    shutil.copytree(os.path.join(REPO, 'rules'), rules)


AFTER = {
    'claude': 'Restart Claude Code (or open a new session). Every subagent now starts with the rules.',
    'codex': 'Open Codex, run /hooks and trust "lean-subagents" once (Codex skips new hooks until trusted).',
    'agy': 'Start a new agy session. Every invoke_subagent call now gets the rules appended to its prompt.',
}


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    lang = argv[argv.index('--lang') + 1] if '--lang' in argv else 'zh'
    if lang not in ('zh', 'en'):
        raise SystemExit('--lang must be zh or en')
    home = os.path.abspath(argv[argv.index('--home') + 1]) if '--home' in argv else os.path.expanduser('~')
    remove, dry = '--uninstall' in argv, '--dry-run' in argv
    targets = [a for a in argv if a in TARGETS] or (list(TARGETS) if 'all' in argv else [])
    if not targets:
        raise SystemExit(f'name at least one of: {", ".join(TARGETS)} (or all)')

    p = paths(home)
    if not remove:
        copy_app(p['app'], dry)
    for t in targets:
        cfg = load(p[t])
        cmd = command(p['app'], t, lang)
        cfg = patch_agy(cfg, cmd, remove) if t == 'agy' else patch_subagent_start(cfg, cmd, remove, p[t])
        save(p[t], cfg, dry)
        if not dry:
            print(f'✓ {t}: {"removed from" if remove else "installed in"} {p[t]}')
            if not remove:
                print(f'  {AFTER[t]}')
    if remove and not dry and not installed_anywhere(p) and os.path.isdir(p['app']):
        shutil.rmtree(p['app'])
        print(f'✓ removed {p["app"]} (no agent uses it any more)')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
