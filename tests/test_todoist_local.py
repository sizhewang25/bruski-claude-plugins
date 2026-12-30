"""Offline checks for the portable task helper."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/todoist-local/scripts/task_api.py'
SPEC = importlib.util.spec_from_file_location('task_api', SCRIPT)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)

TASK = {'id': 'example', 'content': 'Review report', 'priority': 3, 'project_id': 'project'}


class TaskTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        # Never use a real environment, home directory or network connection.
        for p in (patch.dict(api.os.environ, {}, clear=True),
                  patch.object(api.Path, 'home', return_value=self.home),
                  patch.object(api.urllib.request, 'urlopen')):
            p.start()
            self.addCleanup(p.stop)
        self.http = api.urllib.request.urlopen

    def replies(self, *items):
        api.os.environ['TODOIST_API_TOKEN'] = 'test-only'
        self.http.side_effect = [io.BytesIO(json.dumps(item).encode()) for item in items]

    def invoke(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = api.cli(args)
        self.assertNotIn('test-only', out.getvalue() + err.getvalue())
        self.assertEqual(code, 0, err.getvalue())
        return json.loads(out.getvalue())

    def test_credential_order_and_missing_config(self):
        with self.assertRaises(ValueError):
            api.token()
        config = self.home / '.config/todoist/config.json'
        config.parent.mkdir(parents=True)
        config.write_text(json.dumps({'token': 'fixture'}))
        self.assertEqual(api.token(), 'fixture')
        api.os.environ['TODOIST_TOKEN'] = 'secondary'
        self.assertEqual(api.token(), 'secondary')
        api.os.environ['TODOIST_API_TOKEN'] = 'primary'
        self.assertEqual(api.token(), 'primary')
        self.http.assert_not_called()

    def test_add_once_and_confirm_priority_and_date(self):
        due = {'date': '2030-03-20'}
        self.replies(dict(TASK, due=due))
        result = self.invoke('add', '--content', TASK['content'], '--priority', 'p2',
                             '--due', due['date'], '--project-id', 'project')
        self.http.assert_called_once()
        req = self.http.call_args.args[0]
        self.assertEqual(self.http.call_args.kwargs['timeout'], 20)
        self.assertEqual((req.get_method(), req.full_url), ('POST', api.BASE + 'tasks'))
        self.assertEqual(json.loads(req.data), {'content': TASK['content'], 'priority': 3,
                                                'due_string': due['date'], 'project_id': 'project'})
        self.assertEqual(result['priority'], 'P2')
        self.assertEqual(result['due'], due)
        self.assertNotIn('Authorization', req.headers)

    def test_title_search_and_cursor_encoding(self):
        self.replies({'results': [dict(TASK, content='Other')], 'next_cursor': 'a+/='},
                     {'results': [TASK], 'next_cursor': None})
        self.assertEqual(self.invoke('list', '--contains', 'REPORT')['tasks'][0]['id'], 'example')
        self.assertEqual(self.http.call_count, 2)
        self.assertTrue(self.http.call_args.args[0].full_url.endswith('cursor=a%2B%2F%3D'))

    def test_view_update_and_move_routes(self):
        self.replies(TASK, dict(TASK, priority=4), dict(TASK, project_id='next'))
        self.invoke('view', TASK['id'])
        self.invoke('update', TASK['id'], '--priority', 'p1')
        self.invoke('update', TASK['id'], '--project-id', 'next')
        requests = [call.args[0] for call in self.http.call_args_list]
        self.assertEqual([req.get_method() for req in requests], ['GET', 'POST', 'POST'])
        self.assertEqual([req.full_url.removeprefix(api.BASE) for req in requests],
                         ['tasks/example', 'tasks/example', 'tasks/example/move'])
        self.assertEqual(json.loads(requests[1].data), {'priority': 4})
        self.assertEqual(json.loads(requests[2].data), {'project_id': 'next'})

    def test_reject_mixed_move_before_writing(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            api.cli(['update', 'example', '--project-id', 'new', '--priority', 'p4'])
        self.http.assert_not_called()

    def test_unconfirmed_write_is_never_retried(self):
        for reply in (TimeoutError('test-only'), dict(TASK, id='different'), dict(TASK, priority=1)):
            with self.subTest(response=type(reply).__name__):
                self.replies(reply if isinstance(reply, dict) else {})
                if isinstance(reply, Exception):
                    self.http.side_effect = reply
                self.http.reset_mock()
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    self.assertEqual(api.cli(['update', 'example', '--priority', 'p2']), 1)
                self.assertNotIn('test-only', err.getvalue())
                self.http.assert_called_once()
