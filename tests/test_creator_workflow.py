"""Run the explicit creator workflow on a private bare remote and disposable home."""
import importlib.util
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from test_skill_sync import Base, REPO, add_skill

FOLDER = REPO / 'skills/bruski-skill-creator'
spec = importlib.util.spec_from_file_location('workflow', FOLDER / 'scripts/workflow.py')
workflow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(workflow)


class CreatorPolicies(unittest.TestCase):
    def test_explicit_invocation_only(self):
        frontmatter = (FOLDER / 'SKILL.md').read_text().split('---', 2)[1]
        self.assertIn('disable-model-invocation: true', frontmatter.splitlines())
        policy = (FOLDER / 'agents/openai.yaml').read_text()
        self.assertIn('policy:\n  allow_implicit_invocation: false', policy)

    def test_checks_push_destination_too(self):
        for urls in [('https://github.com/' + workflow.REPO, 'git@github.com:another/repo.git'),
                     ('https://github.com/another/repo',)]:
            with patch.object(workflow, 'git', side_effect=urls), self.assertRaises(ValueError):
                workflow.check_origin(Path('.'))


class CreatorWorkflow(Base):
    def setUp(self):
        super().setUp()
        env = patch.dict(os.environ, self.sb.env, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.ok(self.sb.run('setup', '--agent', 'codex', 'claude'))

    def test_worktree_preserves_main_and_sync_checks_both_agents(self):
        root = self.sb.checkout
        with self.assertRaises(ValueError):
            workflow.checkout()  # A local remote must fail the public destination check.
        with patch.object(workflow, 'check_origin'):
            self.assertEqual(workflow.checkout(), root)
        workflow.start(root, 'sample')
        work = root.parent / (root.name + '-skill-sample')
        self.assertEqual(self.sb.git(work, 'branch', '--show-current').strip(), 'skill/sample')
        with self.assertRaises(ValueError):
            workflow.start(root, 'sample')
        add_skill(work, 'sample', 'tooling')
        self.sb.git(work, 'add', 'skills/sample', '.claude-plugin/marketplace.json')
        self.sb.git(work, 'commit', '-m', 'new skill')
        sha = self.sb.git(work, 'rev-parse', 'HEAD').strip()
        self.assertEqual(self.sb.git(root, 'status', '--porcelain'), '')
        with self.assertRaises(subprocess.CalledProcessError):
            workflow.sync(root, sha, ['sample'])
        self.assertFalse((self.sb.codex / 'sample').exists())
        self.sb.git(work, 'push', 'origin', 'skill/sample')
        self.sb.git(self.sb.author, 'fetch', 'origin')
        self.sb.git(self.sb.author, 'merge', '--ff-only', 'origin/skill/sample')
        self.sb.git(self.sb.author, 'push', 'origin', 'main')
        with patch.object(workflow, 'check_origin'):
            workflow.sync(workflow.checkout(), sha, ['sample', 'bruski-skill-creator'])
        for target in (self.sb.codex, self.sb.claude):
            self.assertTrue((target / 'sample/SKILL.md').is_file())
            for rel in ('SKILL.md', 'agents/openai.yaml', 'scripts/workflow.py'):
                self.assertEqual((target / FOLDER.name / rel).read_bytes(), (FOLDER / rel).read_bytes())
        self.assertEqual(self.sb.head(), sha)

    def test_dirty_checkout_stops_before_sync(self):
        draft = self.sb.checkout / 'draft'
        draft.write_text('keep')
        with patch.object(workflow, 'check_origin'), self.assertRaisesRegex(ValueError, 'local edits'):
            workflow.checkout()
        self.assertEqual(draft.read_text(), 'keep')
