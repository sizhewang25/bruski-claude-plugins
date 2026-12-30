#!/usr/bin/env python3
"""Manage tasks with Todoist API v1 using the Python standard library."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = 'https://api.todoist.com/api/v1/'


def token():
    value = os.getenv('TODOIST_API_TOKEN') or os.getenv('TODOIST_TOKEN')
    if not value:
        path = Path.home() / '.config/todoist/config.json'
        value = json.loads(path.read_text()).get('token') if path.exists() else None
    if not isinstance(value, str) or not value.strip():
        raise ValueError('No existing Todoist credential found.')
    return value.strip()


def request(path, payload=None):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={'Content-Type': 'application/json'},
        method='POST' if payload is not None else 'GET',
    )
    # Keep authentication on the original request only.
    req.add_unredirected_header('Authorization', 'Bearer ' + token())
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.load(response)


def summary(task):
    return {
        'id': task['id'], 'content': task['content'],
        'priority': 'P' + str(5 - task['priority']), 'due': task.get('due'),
        'project_id': task.get('project_id'),
        'url': 'https://app.todoist.com/app/task/' + task['id'],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('add', 'update'):
        p = sub.add_parser(name)
        if name == 'update':
            p.add_argument('id')
        p.add_argument('--content', required=name == 'add')
        p.add_argument('--description')
        p.add_argument('--due', help='Todoist date expression, e.g. today or YYYY-MM-DD')
        p.add_argument('--priority', choices=('p1', 'p2', 'p3', 'p4'))
        p.add_argument('--project-id', help='On update, move to this project in a separate call')
    p = sub.add_parser('view')
    p.add_argument('id')
    p = sub.add_parser('list')
    p.add_argument('--contains', default='', help='Case-insensitive task title substring')
    args = parser.parse_args(argv)
    if args.command in ('view', 'update'):
        if not args.id.strip() or args.id in ('.', '..'):
            parser.error('Provide a task ID.')
        task_path = 'tasks/' + urllib.parse.quote(args.id, safe='')
    if args.command in ('add', 'update') and args.content is not None and not args.content.strip():
        parser.error('Task content cannot be blank.')
    started = time.monotonic()
    if args.command == 'list':
        path = 'tasks?limit=200'
        matches = []
        seen = set()
        while path:
            data = request(path)
            matches.extend(summary(t) for t in data['results']
                           if args.contains.casefold() in t['content'].casefold())
            cursor = data.get('next_cursor')
            if cursor in seen:
                raise ValueError('Repeated cursor. Results are incomplete.')
            if cursor:
                seen.add(cursor)
            path = 'tasks?limit=200&cursor=' + urllib.parse.quote(cursor, safe='') if cursor else None
        result = {'tasks': matches}
    elif args.command == 'view':
        result = summary(request(task_path))
    else:
        payload = {key: getattr(args, key) for key in ('content', 'description', 'project_id')
                   if getattr(args, key) is not None}
        if args.due is not None:
            payload['due_string'] = args.due
        if args.priority is not None:
            payload['priority'] = 5 - int(args.priority[1])
        if not payload:
            parser.error('No update fields supplied.')
        path = 'tasks' if args.command == 'add' else task_path
        if args.command == 'update' and args.project_id is not None:
            if len(payload) != 1:
                parser.error('Move the task separately from other updates.')
            path += '/move'
        task = request(path, payload)
        if args.command == 'update' and task.get('id') != args.id:
            raise ValueError('Unexpected task ID. Inspect before retrying.')
        if not task.get('id') or any(task.get(k) != v for k, v in payload.items() if k != 'due_string'):
            raise ValueError('Response does not confirm requested fields. Inspect before retrying.')
        if args.due is not None and not task.get('due'):
            raise ValueError('Response does not confirm a due date. Inspect before retrying.')
        result = summary(task)
    result['elapsed_seconds'] = round(time.monotonic() - started, 3)
    print(json.dumps(result, ensure_ascii=False))


def cli(argv=None):
    try:
        main(argv)
    except urllib.error.HTTPError as error:
        print(f'Todoist HTTP {error.code}. Operation not confirmed. Inspect before retrying.', file=sys.stderr)
        return 1
    except Exception as error:
        # Avoid printing exceptions that could contain request headers or credentials.
        print(f'Todoist operation not confirmed ({type(error).__name__}). Inspect before retrying.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(cli())
