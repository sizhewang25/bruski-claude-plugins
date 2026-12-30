"""Create an isolated skill worktree or verify and sync a merged release."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

REPO = "sizhewang25/bruski-claude-plugins"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def check_origin(root):
    valid = {prefix + REPO + suffix for suffix in ("", ".git")
             for prefix in ("https://github.com/", "git@github.com:", "ssh://git@github.com/")}
    for flags in (["--all"], ["--push", "--all"]):
        urls = git(root, "remote", "get-url", *flags, "origin").splitlines()
        require(len(urls) == 1 and urls[0] in valid, "Check the origin fetch and push destinations.")


def checkout():
    xdg = os.getenv("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg and Path(xdg).is_absolute() else Path.home() / ".config"
    config = os.getenv("BRUSKI_SKILLS_CONFIG") or base / "bruski-skills/config.json"
    cfg = json.loads(Path(config).read_text(encoding="utf-8"))
    root = Path(cfg["checkout"]).expanduser().resolve()
    require(cfg["groups"] == "all", "Selective sync configured. Review group selection first.")
    require(Path(git(root, "rev-parse", "--show-toplevel")).resolve() == root,
            "Expected a configured repository root.")
    check_origin(root)
    require(git(root, "branch", "--show-current") == "main" and
            git(root, "rev-parse", "--abbrev-ref", "@{u}") == "origin/main",
            "Expected main tracking origin/main in the configured checkout.")
    require(not git(root, "status", "--porcelain"), "Preserve local edits. Review git status first.")
    git(root, "fetch", "origin", "main")
    require(git(root, "rev-list", "--count", "origin/main..HEAD") == "0",
            "Local main contains unpublished commits. Reconcile them first.")
    return root


def start(root, name):
    folder = root.parent / f"{root.name}-skill-{name}"
    branch = f"skill/{name}"
    require(not folder.exists() and not folder.is_symlink(), "Review the existing worktree path.")
    require(not git(root, "ls-remote", "--heads", "origin", "refs/heads/" + branch),
            "Remote branch already exists. Check its PR before resuming.")
    git(root, "worktree", "add", "--no-track", "-b", branch, str(folder), "origin/main")
    print(folder)


def sync(root, sha, names):
    require(re.fullmatch("[0-9a-f]{40}", sha), "Supply the full merge SHA.")
    git(root, "merge-base", "--is-ancestor", sha, "origin/main")
    for name in names:
        git(root, "cat-file", "-e", f"origin/main:skills/{name}/SKILL.md")
    command = [sys.executable, "scripts/skill-sync.py"]
    subprocess.run(command + ["sync", "--dry-run"], cwd=root, check=True)
    subprocess.run(command + ["sync"], cwd=root, check=True)
    status = json.loads(subprocess.check_output(command + ["status", "--json"], cwd=root))
    head = git(root, "rev-parse", "HEAD")
    git(root, "merge-base", "--is-ancestor", sha, head)
    require(head == git(root, "rev-parse", "origin/main") and not status["checkout"]["dirty"],
            "Recheck main and its upstream.")
    require(status["selection"]["groups"] == "all" and status["destinations"],
            "Full sync could not be verified.")
    for dest in status["destinations"]:
        missing = set(names) - set(dest["skills"].get("current", []))
        require(not missing and dest["recorded_revision"] == head and dest["result"] == "ok",
                f"Check {dest['key']} at {dest['path']}. Unverified skills: {sorted(missing)}")
        print(f"{dest['key']} {dest['path']} at {head}: {', '.join(names)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("start").add_argument("name")
    release = commands.add_parser("sync")
    release.add_argument("merge_sha")
    release.add_argument("names", nargs="+")
    args = parser.parse_args()
    names = [args.name] if args.action == "start" else args.names
    for name in names:
        require(len(name) <= 64 and re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)*", name),
                "Use a lowercase hyphenated skill name.")
    root = checkout()
    if args.action == "start":
        start(root, args.name)
    else:
        sync(root, args.merge_sha, names)


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Workflow stopped: {exc}")
