"""python3 -m unittest discover -s tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import install  # noqa: E402
import lean_subagents as ls  # noqa: E402

SCRIPT = os.path.join(ROOT, 'lean_subagents.py')


def hook(target, event, lang='zh'):
    r = subprocess.run([sys.executable, SCRIPT, 'hook', target, '--lang', lang],
                       input=event if isinstance(event, str) else json.dumps(event),
                       capture_output=True, text=True)
    return r.returncode, (json.loads(r.stdout) if r.stdout.strip() else None)


class Hooks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        with open(os.path.join(self.tmp, 'SUBAGENTS.md'), 'w') as f:
            f.write('passcode lime-42')
        self.sub = os.path.join(self.tmp, 'a', 'b')
        os.makedirs(self.sub)

    def test_claude_full_rules_and_project_notes(self):
        code, out = hook('claude', {'hook_event_name': 'SubagentStart', 'agent_type': 'general-purpose',
                                    'cwd': self.sub})
        self.assertEqual(code, 0)
        hso = out['hookSpecificOutput']
        self.assertEqual(hso['hookEventName'], 'SubagentStart')
        self.assertIn('子代理守则', hso['additionalContext'])
        self.assertIn('不超过 15 行', hso['additionalContext'])
        self.assertIn('lime-42', hso['additionalContext'])

    def test_readonly_types_get_short_rules(self):
        for t in ('Explore', 'explorer', 'web-fetch', 'Plan'):
            _, out = hook('codex', {'agent_type': t, 'cwd': self.tmp})
            text = out['hookSpecificOutput']['additionalContext']
            self.assertIn('只读', text, t)
            self.assertNotIn('不超过 15 行', text, t)

    def test_english(self):
        _, out = hook('codex', {'agent_type': 'worker'}, lang='en')
        self.assertIn('Subagent rules', out['hookSpecificOutput']['additionalContext'])

    def test_agy_flat_args(self):
        ev = {'toolCall': {'name': 'invoke_subagent',
                           'args': {'Prompt': 'do X', 'Role': 'r', 'TypeName': 'self'}}, 'cwd': self.tmp}
        _, out = hook('agy', ev)
        self.assertEqual(out['decision'], 'allow')
        self.assertTrue(out['overwrite']['Prompt'].startswith('do X\n\n' + ls.MARKER))
        self.assertIn('lime-42', out['overwrite']['Prompt'])

    def test_agy_list_args_and_idempotent(self):
        already = 'done\n\n' + ls.MARKER + ' rules'
        ev = {'toolCall': {'name': 'invoke_subagent', 'args': {'Subagents': [
            {'Prompt': 'a', 'TypeName': 'research'}, {'Prompt': already}]}}}
        _, out = hook('agy', ev)
        specs = out['overwrite']['Subagents']
        self.assertIn('只读', specs[0]['Prompt'])
        self.assertEqual(specs[1]['Prompt'], already)
        _, out2 = hook('agy', {'toolCall': {'name': 'invoke_subagent', 'args': {'Prompt': already}}})
        self.assertIsNone(out2)

    def test_agy_ignores_other_tools(self):
        _, out = hook('agy', {'toolCall': {'name': 'run_command', 'args': {'CommandLine': 'ls'}}})
        self.assertIsNone(out)

    def test_fail_open_on_garbage(self):
        code, out = hook('claude', 'not json{')
        self.assertEqual((code, out), (0, None))

    def test_user_override(self):
        home = tempfile.mkdtemp()
        os.makedirs(os.path.join(home, '.config', 'lean-subagents'))
        with open(os.path.join(home, '.config', 'lean-subagents', 'zh.md'), 'w') as f:
            f.write('MY OWN RULES')
        r = subprocess.run([sys.executable, SCRIPT, 'hook', 'claude'], input='{"agent_type":"x","cwd":"/"}',
                           capture_output=True, text=True, env={**os.environ, 'HOME': home})
        self.assertIn('MY OWN RULES', r.stdout)


class EdgeCases(unittest.TestCase):
    def test_readonly_env_empty_or_invalid_falls_back(self):
        for val in ('', '   ', '(['):
            os.environ['LEAN_SUBAGENTS_READONLY'] = val
            try:
                self.assertFalse(ls.is_readonly('general-purpose'), repr(val))
                self.assertTrue(ls.is_readonly('Explore'), repr(val))
            finally:
                del os.environ['LEAN_SUBAGENTS_READONLY']

    def test_readonly_needs_full_match(self):
        self.assertFalse(ls.is_readonly('explore-and-fix'))
        self.assertTrue(ls.is_readonly('explore\n'))  # stripped, still the same type

    def test_notes_search_stops_at_symlinked_home(self):
        real = tempfile.mkdtemp()
        with open(os.path.join(real, 'SUBAGENTS.md'), 'w') as f:
            f.write('outside home')
        home_real = os.path.join(real, 'home')
        os.makedirs(os.path.join(home_real, 'proj'))
        link = os.path.join(tempfile.mkdtemp(), 'homelink')
        os.symlink(home_real, link)
        old = os.environ['HOME']
        os.environ['HOME'] = link
        try:
            self.assertEqual(ls.project_notes(os.path.join(home_real, 'proj')), (None, None))
        finally:
            os.environ['HOME'] = old

    def test_agy_workspace_paths_as_string(self):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, 'SUBAGENTS.md'), 'w') as f:
            f.write('lime-42')
        _, out = hook('agy', {'toolCall': {'name': 'invoke_subagent', 'args': {'Prompt': 'x'}},
                              'workspacePaths': d})
        self.assertIn('lime-42', out['overwrite']['Prompt'])


class Installer(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.home, '.claude'))
        with open(os.path.join(self.home, '.claude', 'settings.json'), 'w') as f:
            json.dump({'model': 'x', 'hooks': {'SubagentStart': [{'hooks': [{'type': 'command', 'command': 'mine'}]}],
                                               'PreToolUse': [{'matcher': 'Bash', 'hooks': []}]}}, f)
        self.p = install.paths(self.home)

    def run_install(self, *args):
        install.main(list(args) + ['--home', self.home])

    def read(self, t):
        with open(self.p[t]) as f:
            return json.load(f)

    def test_install_keeps_existing_and_is_idempotent(self):
        self.run_install('claude', 'codex', 'agy')
        self.run_install('claude', 'codex', 'agy', '--lang', 'en')
        c = self.read('claude')
        self.assertEqual(c['model'], 'x')
        self.assertIn('PreToolUse', c['hooks'])
        cmds = [h['command'] for g in c['hooks']['SubagentStart'] for h in g['hooks']]
        self.assertEqual(cmds[0], 'mine')
        self.assertEqual(sum(install.TAG in x for x in cmds), 1)
        self.assertIn('--lang en', cmds[1])
        self.assertEqual(len(self.read('codex')['hooks']['SubagentStart']), 1)
        self.assertEqual(self.read('agy')['lean-subagents']['PreToolUse'][0]['matcher'], 'invoke_subagent')
        self.assertTrue(os.path.isfile(os.path.join(self.p['app'], 'rules', 'zh.md')))
        baks = [f for f in os.listdir(os.path.join(self.home, '.claude')) if '.bak-lean-subagents-' in f]
        self.assertTrue(baks)

    def test_uninstall_restores_and_cleans_up(self):
        self.run_install('claude', 'agy')
        self.run_install('claude', '--uninstall')
        c = self.read('claude')
        self.assertEqual(c['hooks']['SubagentStart'], [{'hooks': [{'type': 'command', 'command': 'mine'}]}])
        self.assertTrue(os.path.isdir(self.p['app']))  # agy still uses it
        self.run_install('agy', '--uninstall')
        self.assertNotIn('lean-subagents', self.read('agy'))
        self.assertFalse(os.path.isdir(self.p['app']))

    def test_installed_command_runs(self):
        self.run_install('codex')
        cmd = self.read('codex')['hooks']['SubagentStart'][0]['hooks'][0]['command']
        r = subprocess.run(cmd, shell=True, input='{"agent_type":"worker"}', capture_output=True, text=True)
        self.assertIn('子代理守则', json.loads(r.stdout)['hookSpecificOutput']['additionalContext'])

    def test_refuses_unexpected_shapes_without_writing(self):
        bad = [[], None, {'hooks': []}, {'hooks': {'SubagentStart': {'matcher': '', 'hooks': []}}}]
        for content in bad:
            with open(self.p['claude'], 'w') as f:
                json.dump(content, f)
            with self.assertRaises(SystemExit, msg=repr(content)):
                self.run_install('claude')
            self.assertEqual(self.read('claude'), content)

    def test_refuses_broken_json(self):
        with open(self.p['claude'], 'w') as f:
            f.write('{broken')
        with self.assertRaises(SystemExit):
            self.run_install('claude')


if __name__ == '__main__':
    unittest.main()
