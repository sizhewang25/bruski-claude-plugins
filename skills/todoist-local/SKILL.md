---
name: todoist-local
description: Create, update, move, view or search active Todoist tasks using task_api.py and the Todoist API. Use when the user requests the Python helper or the td CLI is unavailable and an existing API token is configured.
---

# Todoist task helper

Run the Python 3.9+ script from this skill directory or use its absolute path. It sends requests to the [Todoist API](https://developer.todoist.com/api/v1/) and needs network access. The helper uses the standard library and works independently of the `td` CLI.

## Authentication

The helper uses an existing `TODOIST_API_TOKEN`, then `TODOIST_TOKEN`, then the `token` field of `~/.config/todoist/config.json`. Keep credentials out of chat, command arguments, logs and the repository. If no credential is available, ask the user to configure one privately. Do not inspect or print the token.

## Commands

```sh
python3 scripts/task_api.py list --contains 'article'
python3 scripts/task_api.py view TASK_ID
python3 scripts/task_api.py add --content 'Discuss article' --description 'Review the methods' --priority p2 --due today
python3 scripts/task_api.py update TASK_ID --priority p1 --due tomorrow
python3 scripts/task_api.py update TASK_ID --project-id PROJECT_ID
```

- Use a known task ID directly. Search only when needed. The list command follows pagination and filters active task titles case-insensitively. Resolve ambiguous matches before writing.
- Create or change tasks only as requested. For a new task, use one add call. Include `--project-id` on creation if specified. Move an existing task in a separate update call. Combining a move with field changes is rejected before any network request.
- Use `p1` for highest priority through `p4` for lowest. Pass a Todoist date expression or an ISO date via `--due`. Check the returned date against the user's intent.
- Confirm success from the JSON response, including the task ID, URL and requested fields. Each request times out after 20 seconds. On a timeout or unconfirmed write, inspect the task by ID or search for the new title before retrying. A failed confirmation can follow a successful write.
- For operations outside this helper's scope, use a supported connector or the official `td` CLI if available.
