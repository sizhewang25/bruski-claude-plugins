---
name: brain-find
description: Find any note, diary or file in the user's Bruski Brain Obsidian vault (bruski_brain) by name, title, alias, date or content, from any working directory, and configure where that vault lives on this device. Use it whenever the user asks to find, locate, open or pull up a note, diary entry, plan, project doc or drawing in their vault, including phrasings like "找到…", "找一下…", "在 bruski brain 里找…", "打开…那篇笔记", "我那篇关于…的日记在哪", "12月3号的日记", or "where is my note on …", and when they ask where the vault is or want to set or change its path. Not for writing diaries or reorganizing the inbox.
compatibility: Python 3.9+ (standard library only). macOS or Linux.
---

# brain-find

Locate notes in Bruski Brain quickly, wherever the current working directory is.
The bundled script `scripts/brain_find.py` (in this skill's base directory) does
the searching; run it rather than walking the vault by hand.

## Vault path (per device)

The vault lives at a different path on each device, so each device keeps its own
setting in `~/.config/bruski-skills/brain-vault.json` (outside the repository, never
synced). Once that file exists, every call follows it. The script never silently
switches to an auto-detected path.

Order of precedence: `--vault PATH` for a single call, then `$BRUSKI_BRAIN_VAULT` if set,
then the config file. `$OBSIDIAN_VAULT` is ignored, because it may name a different vault.

**First use on a device.** If `find` or `where` exits with code 3 (not configured, or the
saved path no longer exists), its message lists the candidates it detected from Obsidian's
vault registry and the usual location:

1. Show the user the candidates and ask which one is Bruski Brain, or ask for the path if
   none were detected. Do not pick one yourself.
2. Save the answer: `python3 scripts/brain_find.py config --vault <path>`. It refuses a
   folder without `.obsidian/`.
3. Run the original search again.

```bash
python3 scripts/brain_find.py where     # configured path and its source
python3 scripts/brain_find.py detect    # candidates on this device and the current setting
python3 scripts/brain_find.py config --vault /path/to/bruski_brain   # save or change
```

When the user asks to set or change the vault path, run `config` with their path. Never
edit Obsidian's or an agent's configuration files.

## Finding a note

1. Pull the target out of the request. Drop the command words (`找到`, `在 bruski brain
   obsidian vault`, `find`) and the surrounding quotes. Keep the title exactly as written:
   `在 bruski brain obsidian vault 找到 “只读日历聚合方案”` becomes `只读日历聚合方案`.
2. Choose the call:
   - A title or topic: `find "<target>"`.
   - A diary for a day: resolve relative days (`昨天`, `上周五`) to a date from today's
     date yourself, then `find --date YYYY-MM-DD`. Explicit dates such as `2026-12-03` or
     `12月3日` in the query are parsed by the script, and a date without a year means
     the most recent past one.
   - A diary about something (`我写飞牛的那篇日记`): drop the generic word (`日记`,
     `笔记`, `note`) and limit to the diary folder: `find 飞牛 --folder "01 Daily"`.
   - Words that would appear in the body rather than the title: add `--content always`.
3. Run `python3 scripts/brain_find.py find ...`. Results are ranked 0 to 100 and each one
   says why it matched: exact file name, title or alias, date, or content hits. Note bodies
   are searched automatically when nothing matches the name strongly. Add `--json` if you
   need to parse the output.
4. Report the result:
   - One clear winner (score 90 or more, well ahead of the rest): give the vault-relative
     path and the absolute path, then read it and give a two- or three-line summary of
     what it says. Open or edit it only if the user asks.
   - Several close matches: list the top few with their paths and why they matched, and
     ask which one the user means.
   - No match: say so, then retry once with a shorter or translated query. The vault mixes
     Chinese and English, so try the other language and key words from the title. If a
     date has no diary, the script lists the nearest ones; pass that on.
   - Mark results under an `Archive/` folder as archived.

Exit codes: 0 found, 1 nothing found, 2 bad arguments, 3 vault not configured or missing (see above).

## Example

```text
User: /brain-find 在 bruski brain obsidian vault 找到 “只读日历聚合方案”
Run:  python3 scripts/brain_find.py find 只读日历聚合方案
Out:  100  20 Outputs/Projects/Personal Cloud Hub/只读日历聚合方案.md
           file name: exact · modified 2026-12-12 11:51
```
