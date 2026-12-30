---
name: bruski-skill-creator
description: Use only when the user explicitly invokes bruski-skill-creator to create, update or release shared skills through sizhewang25/bruski-claude-plugins and sync the configured device.
disable-model-invocation: true
---

# Bruski Skill Creator

Run this workflow only when the user explicitly calls `bruski-skill-creator`. Quoted examples, a generic skill request and invoking `skill-creator` alone do not activate it. Leave the system creator, global instructions and agent settings unchanged.

The target is the public [bruski-claude-plugins repository](https://github.com/sizhewang25/bruski-claude-plugins). Honor the requested stopping point. A draft stays local. A PR-only request stops at the PR. For an authorized release, proceed through testing, PR, merge and full device sync. Naming this skill alone does not authorize public disclosure. Reuse permission already given for the task.

## Prepare an isolated change

1. Identify the desired behavior, examples, skill name and intended group. Reuse the host's skill authoring guidance where available. Keep shared instructions portable.
2. Set `FLOW` to the absolute path of this skill's `scripts/workflow.py`. With Git, Python 3.9+ and an existing skill-sync configuration, run `python3 "$FLOW" start "$NAME"`. Use the printed worktree for edits. The helper discovers the device checkout from its sync configuration and keeps scheduled sync on main. For a retry, inspect existing worktrees, branches and open PRs before starting another change.
3. Read the worktree's AGENTS.md and README.md. Update `skills/<name>/SKILL.md` and any necessary resources. Register the folder in `.claude-plugin/marketplace.json`, update the README table, and cover relevant behavior in tests. Keep external setup separate from the installer. Preserve opt-in invocation settings on updates.

## Validate and release

Work inside the isolated worktree. Stage only intended paths. Review the complete staged diff including new files and check for private details, absolute home paths, credentials, generated files and unrelated edits. Inspect the actual files before publishing. Keep private inputs in a temporary directory outside the repository.

- Validate frontmatter, run each changed helper against safe fixtures, then run `git diff --cached --check` and `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests`. Check both installation targets. Use a temporary home for installation tests. Test network writes with mocks.
- For a public PR, commit the reviewed files, inspect the commit list and diff against `origin/main`, then push the feature branch. Use GitHub CLI or an equivalent authorized connector. Reuse an existing matching PR on retries. Include changes, dependencies and actual validation results in the PR body.

```sh
BRANCH=$(git branch --show-current)
HEAD_SHA=$(git rev-parse HEAD)
git push -u origin "$BRANCH"
gh pr create --base main --head "$BRANCH" --title "$TITLE" --body-file "$BODY_FILE"
gh pr view "$PR" --json url,state,baseRefName,headRefOid,mergeable,mergeStateStatus,reviewDecision,statusCheckRollup
```

Confirm the base is main and the PR head is the exact tested commit. Wait for pending checks. Resolve failures or required review before merging. If no checks are configured, report local results separately. Never force a merge. After any code change, rerun the affected checks and verify the new head.

```sh
gh pr merge "$PR" --squash --match-head-commit "$HEAD_SHA"
gh pr view "$PR" --json state,mergeCommit,url,statusCheckRollup
```

## Verify the deployment

After GitHub confirms MERGED, use the full merge commit ID and one or more released names. Run `python3 "$FLOW" sync "$MERGE_SHA" "$NAME"`. The helper checks the upstream history, previews the configured full sync, applies it and verifies every configured destination. It never changes the selected groups or schedule.

If a conflict occurs, preserve the exact paths and content. Reconcile local edits with the user. Only move a local copy aside when authorized and backed up. Retry sync after resolving the conflict. Never substitute a partial install for a successful full sync. After a failed or ambiguous GitHub operation, check the actual PR state before retrying.

Report the PR, merge commit, tests, destination status, missing dependencies and any unsynced copies. Other devices need their own sync. Clean up only the temporary worktree created for this task after checking it is clean and merged.
