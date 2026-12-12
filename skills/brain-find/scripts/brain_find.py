#!/usr/bin/env python3
"""Locate notes in the Bruski Brain Obsidian vault, and configure its path.

Commands:
  where                 Print the configured vault path.
  detect                List candidate vault paths found on this device.
  config --vault PATH   Save the vault path for this device (first use).
  find QUERY ...        Rank notes by name, title/aliases, date and content.

Standard library only (Python 3.9+).
"""
import argparse
import datetime as dt
import difflib
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

VAULT_NAME = "bruski_brain"
ENV_VAR = "BRUSKI_BRAIN_VAULT"
CONFIG_FILE = Path(
    os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
) / "bruski-skills" / "brain-vault.json"
OBSIDIAN_REGISTRIES = [
    Path.home() / "Library/Application Support/obsidian/obsidian.json",  # macOS
    Path.home() / ".config/obsidian/obsidian.json",  # Linux
    Path.home() / ".var/app/md.obsidian.Obsidian/config/obsidian/obsidian.json",  # Flatpak
]
DEFAULT_GUESSES = [Path.home() / "bruski" / VAULT_NAME]
TEXT_SUFFIXES = {".md", ".canvas", ".base", ".txt"}
SKIP_DIRS = {"node_modules", "__pycache__"}


# ---------------------------------------------------------------- vault path

def is_vault(path):
    return path.is_dir() and (path / ".obsidian").is_dir()


def read_config():
    """Return the saved vault path string, or None."""
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8")).get("vault") or None
    except (OSError, ValueError):
        return None


def detect_vaults():
    """Candidate vault paths on this device, best first, for the user to confirm."""
    found = []
    for registry in OBSIDIAN_REGISTRIES:
        try:
            vaults = json.loads(registry.read_text(encoding="utf-8")).get("vaults", {})
        except (OSError, ValueError):
            continue
        for entry in vaults.values():
            path = Path(entry.get("path", ""))
            if path.name == VAULT_NAME and is_vault(path):
                found.append((path.resolve(), f"Obsidian registry ({registry})"))
    for path in DEFAULT_GUESSES:
        if is_vault(path):
            found.append((path.resolve(), "default location"))
    unique, seen = [], set()
    for path, source in found:
        if path not in seen:
            seen.add(path)
            unique.append((path, source))
    return unique


def resolve_vault(explicit=None):
    """Return (path, source) or (None, reason).

    The per-device config file is the source of truth. Detection never decides
    silently: without a config the caller must confirm a path and save it.
    """
    if explicit:
        path = Path(explicit).expanduser()
        return (path.resolve(), "--vault") if is_vault(path) else (None, f"--vault {path} is not an Obsidian vault")
    if os.environ.get(ENV_VAR):
        path = Path(os.environ[ENV_VAR]).expanduser()
        return (path.resolve(), f"${ENV_VAR}") if is_vault(path) else (None, f"${ENV_VAR}={path} is not an Obsidian vault")
    saved = read_config()
    if saved:
        path = Path(saved).expanduser()
        if is_vault(path):
            return path.resolve(), str(CONFIG_FILE)
        return None, f"configured vault {path} (in {CONFIG_FILE}) is missing or not an Obsidian vault"
    return None, f"not configured on this device ({CONFIG_FILE} does not exist)"


def unresolved_help(reason):
    lines = [f"error: {reason}"]
    candidates = detect_vaults()
    if candidates:
        lines.append("detected candidates (confirm one with the user, then save it):")
        lines += [f"  {path}\t({source})" for path, source in candidates]
    else:
        lines.append(f"no {VAULT_NAME} vault detected; ask the user for its path")
    lines.append(f"save with: brain_find.py config --vault /path/to/{VAULT_NAME}")
    return "\n".join(lines)


# ---------------------------------------------------------------- matching

def norm(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"[\s\-_·.,，。:：'\"“”‘’「」《》()（）\[\]【】/\\]+", "", text)


def tokens(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return [t for t in re.split(r"[\s\-_·.,，。:：'\"“”‘’「」《》()（）\[\]【】/\\]+", text) if t]


DATE_PATTERNS = [
    re.compile(r"(?P<y>\d{4})[-/.年](?P<m>\d{1,2})[-/.月](?P<d>\d{1,2})[日号]?"),
    re.compile(r"(?P<m>\d{1,2})月(?P<d>\d{1,2})[日号]?"),
]


def parse_date(text, today=None):
    today = today or dt.date.today()
    for pattern in DATE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        parts = match.groupdict()
        year = int(parts.get("y") or today.year)
        try:
            day = dt.date(year, int(parts["m"]), int(parts["d"]))
        except ValueError:
            continue
        if not parts.get("y") and day > today:  # "12月3日" without a year: latest past one
            day = day.replace(year=year - 1)
        return day
    return None


FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.S)


def note_names(path, text):
    """Title-like strings: frontmatter title/aliases and first H1."""
    names = []
    fm = FRONTMATTER.match(text)
    body = text
    if fm:
        block = fm.group(1)
        body = text[fm.end():]
        for key in ("title", "aliases", "alias"):
            m = re.search(rf"^{key}:[ \t]*(.*)$", block, re.M)
            if not m:
                continue
            value = m.group(1).strip()
            if value.startswith("["):
                names += [v.strip(" '\"") for v in value.strip("[]").split(",")]
            elif value:
                names.append(value.strip("'\""))
            else:  # YAML list on following lines
                for line in block[m.end():].splitlines()[1:]:
                    item = re.match(r"^\s*-\s*(.+)$", line)
                    if not item:
                        break
                    names.append(item.group(1).strip("'\" "))
    h1 = re.search(r"^#\s+(.+)$", body, re.M)
    if h1:
        names.append(h1.group(1).strip())
    return [n for n in names if n]


def name_score(query_n, query_tokens, name):
    """0-100 similarity between a query and one name."""
    name_n = norm(name)
    if not name_n or not query_n:
        return 0, ""
    if name_n == query_n:
        return 100, "exact"
    if query_n in name_n:
        return 85 + int(10 * len(query_n) / len(name_n)), "name contains query"
    if name_n in query_n and len(name_n) >= max(2, 0.4 * len(query_n)):
        return 60 + int(20 * len(name_n) / len(query_n)), "query contains name"
    if len(query_tokens) > 1 and all(norm(t) in name_n for t in query_tokens):
        return 75, "all words in name"
    ratio = difflib.SequenceMatcher(None, query_n, name_n).ratio()
    if ratio >= 0.7:
        return int(70 * ratio), f"similar ({ratio:.2f})"
    return 0, ""


def walk(vault, include_hidden=False):
    for root, dirs, files in os.walk(vault):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and (include_hidden or not d.startswith("."))]
        for name in files:
            if include_hidden or not name.startswith("."):
                yield Path(root) / name


def read_text(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def find(vault, query, date=None, folder=None, content="auto", limit=10, today=None):
    query = query.strip().strip("\"'“”‘’「」《》")
    date = date or (parse_date(query, today) if query else None)
    date_s = date.isoformat() if date else None
    query_n, query_tokens = norm(query), tokens(query)
    base = vault / folder if folder else vault
    results = {}

    def add(path, score, why):
        rel = path.relative_to(vault).as_posix()
        if rel not in results or results[rel]["score"] < score:
            results[rel] = {"path": rel, "score": score, "why": why}

    files = [p for p in walk(base) if p.is_file()]
    for path in files:
        stem = path.name[:-len(".excalidraw.md")] if path.name.endswith(".excalidraw.md") else path.stem
        if date_s and stem.startswith(date_s):
            add(path, 100 if stem == date_s else 90, f"date {date_s}")
        if query_n and not (date_s and norm(query) == norm(date_s)):
            score, why = name_score(query_n, query_tokens, stem)
            if score:
                add(path, score, f"file name: {why}")
            rel_n = norm(path.relative_to(vault).as_posix())
            if len(query_tokens) > 1 and all(norm(t) in rel_n for t in query_tokens):
                add(path, 70, "all words in path")
        if path.suffix in {".md"}:
            if query_n:
                text = None
                if path.stat().st_size < 2_000_000:
                    text = read_text(path)
                    for name in note_names(path, text):
                        score, why = name_score(query_n, query_tokens, name)
                        if score:
                            add(path, score - 2, f"title/alias '{name}': {why}")
            # date in frontmatter (e.g. date: 2026-12-03) counts for diaries
            if date_s and stem != date_s:
                text = read_text(path) if path.stat().st_size < 2_000_000 else ""
                fm = FRONTMATTER.match(text)
                if fm and re.search(rf"^(date|created|time):[ \t]*['\"]?{date_s}", fm.group(1), re.M | re.I):
                    add(path, 80, f"frontmatter date {date_s}")

    if date_s and not any(r["why"].startswith(("date", "frontmatter date")) for r in results.values()):
        # No note for that day: offer the nearest diaries on either side.
        diaries = []
        for path in files:
            m = re.match(r"(\d{4}-\d{2}-\d{2})", path.name)
            if m and path.suffix == ".md":
                try:
                    diaries.append((abs((dt.date.fromisoformat(m.group(1)) - date).days), path))
                except ValueError:
                    pass
        for gap, path in sorted(diaries, key=lambda d: (d[0], str(d[1])))[:3]:
            add(path, max(10, 30 - gap), f"no note dated {date_s}; nearest ({gap} day(s) away)")

    strong = [r for r in results.values() if r["score"] >= 80]
    if query_n and (content == "always" or (content == "auto" and not strong)):
        needles = [query.casefold()] + ([t for t in query_tokens if len(t) > 1] if len(query_tokens) > 1 else [])
        for path in files:
            if path.suffix not in TEXT_SUFFIXES or path.stat().st_size > 2_000_000:
                continue
            text = read_text(path).casefold()
            hits = text.count(needles[0])
            if hits:
                add(path, min(55, 40 + 3 * hits), f"content: {hits} exact hit(s)")
            elif len(needles) > 1 and all(n in text for n in needles[1:]):
                add(path, 35, "content: all words")

    ranked = sorted(results.values(), key=lambda r: (-r["score"], r["path"]))[:limit]
    for r in ranked:
        full = vault / r["path"]
        r["absolute"] = str(full)
        r["modified"] = dt.datetime.fromtimestamp(full.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        r["archived"] = "/archive/" in ("/" + r["path"].casefold())
    return {"vault": str(vault), "query": query, "date": date_s, "results": ranked}


# ---------------------------------------------------------------- CLI

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--vault", help="Vault path for this call (overrides saved settings)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("where", help="Show the configured vault path")
    sub.add_parser("detect", help="List candidate vault paths on this device")
    cfg = sub.add_parser("config", help="Save the vault path for this device")
    cfg.add_argument("--vault", dest="save", required=True)
    f = sub.add_parser("find", help="Find notes")
    f.add_argument("query", nargs="*", default=[])
    f.add_argument("--date", help="YYYY-MM-DD; find that day's diary and dated notes")
    f.add_argument("--folder", help="Limit to a folder, relative to the vault root")
    f.add_argument("--content", choices=["auto", "always", "never"], default="auto",
                   help="Search note bodies: auto = only when no strong name match")
    f.add_argument("--limit", type=int, default=10)
    f.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.cmd == "config":
        path = Path(args.save).expanduser().resolve()
        if not is_vault(path):
            print(f"error: {path} has no .obsidian folder; not an Obsidian vault", file=sys.stderr)
            return 2
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        previous = read_config()
        CONFIG_FILE.write_text(json.dumps({"vault": str(path)}, indent=2) + "\n", encoding="utf-8")
        if previous and Path(previous).expanduser().resolve() != path:
            print(f"replaced previous setting {previous}")
        print(f"saved {path} to {CONFIG_FILE}")
        return 0

    if args.cmd == "detect":
        candidates = detect_vaults()
        for path, source in candidates:
            print(f"{path}\t({source})")
        saved = read_config()
        print(f"configured: {saved or 'none'}  ({CONFIG_FILE})")
        return 0 if candidates else 1

    vault, source = resolve_vault(args.vault)
    if not vault:
        print(unresolved_help(source), file=sys.stderr)
        return 3
    if args.cmd == "where":
        print(f"{vault}\t(from {source})")
        return 0

    query = " ".join(args.query)
    date = None
    if args.date:
        try:
            date = dt.date.fromisoformat(args.date)
        except ValueError:
            print("error: --date must be YYYY-MM-DD", file=sys.stderr)
            return 2
    if not query and not date:
        print("error: give a query or --date", file=sys.stderr)
        return 2
    report = find(vault, query, date=date, folder=args.folder, content=args.content, limit=args.limit)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["results"] else 1
    print(f"vault: {vault}  (from {source})")
    if not report["results"]:
        print("no matches")
        return 1
    for r in report["results"]:
        flag = "  [archived]" if r["archived"] else ""
        print(f"{r['score']:>3}  {r['path']}{flag}\n     {r['why']} · modified {r['modified']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
