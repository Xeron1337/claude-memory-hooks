#!/usr/bin/env python3
"""Install or remove each hook separately.

  python3 install.py list                         what exists and what is installed
  python3 install.py add memory_recall            show the change
  python3 install.py add memory_recall --apply    make it (a backup of settings.json is kept)
  python3 install.py remove memory_recall --apply

It edits ~/.claude/settings.json (or --settings FILE) and nothing else. The hook runs from this
folder: move the folder and you need to add the hooks again. Other hooks in the file are kept.
"""
import argparse
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
EDITS = "Write|Edit|MultiEdit"
# name -> [(event, matcher or None, timeout in seconds)]
HOOKS = {
    "memory_recall": [("UserPromptSubmit", None, 10)],
    "vault_recall": [("UserPromptSubmit", None, 10)],
    "spawned_brief_recall": [("UserPromptSubmit", None, 10)],
    "session_resume": [("SessionStart", "startup|clear", 15)],
    "memory_index_check": [("SessionStart", "startup|clear", 10)],
    "memory_write_gate": [("PreToolUse", EDITS, 10)],
    "memory_write_guard": [("PreToolUse", EDITS, 10)],
    "memory_author_stamp": [("PostToolUse", "Write", 10)],
    "memory_provenance_hint": [("PostToolUse", "Write", 10)],
    "ask_recall_gate": [("Stop", None, 15), ("PreToolUse", "AskUserQuestion", 15)],
}


def ours(hook, name):
    """True for a command that runs this hook file, from this or an older copy of the folder."""
    return "hooks/%s.py" % name in str(hook.get("command") or "").replace("\\", "/")


def strip(settings, name):
    """Remove the hook everywhere; drop only the groups and events that this emptied."""
    hooks, removed = settings.get("hooks") or {}, 0
    for event in list(hooks):
        groups = []
        for g in hooks[event]:
            keep = [h for h in g.get("hooks", []) if not ours(h, name)]
            gone = len(g.get("hooks", [])) - len(keep)
            removed += gone
            if keep or not gone:
                groups.append(dict(g, hooks=keep) if gone else g)
        if groups:
            hooks[event] = groups
        elif hooks[event]:
            del hooks[event]
    return removed


def add(settings, name):
    """Add the hook in its own group, so that removing it touches nothing else."""
    strip(settings, name)   # adding twice must not run it twice
    script = os.path.join(HERE, "hooks", name + ".py").replace("\\", "/")
    command = '"%s" "%s"' % (sys.executable.replace("\\", "/"), script)
    for event, matcher, timeout in HOOKS[name]:
        group = {"hooks": [{"type": "command", "command": command, "timeout": timeout}]}
        if matcher:
            group = dict(matcher=matcher, **group)
        settings.setdefault("hooks", {}).setdefault(event, []).append(group)


def main(argv=None):
    """Command line."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=("list", "add", "remove"))
    ap.add_argument("names", nargs="*", metavar="hook")
    ap.add_argument("--settings", default=os.path.join(os.path.expanduser("~"), ".claude", "settings.json"))
    ap.add_argument("--apply", action="store_true", help="write the file; without it nothing changes")
    args = ap.parse_intermixed_args(argv)   # flags may stand before or after the names
    path = os.path.realpath(args.settings)   # settings.json is often a symlink into dotfiles
    try:
        with open(path, encoding="utf-8-sig") as f:
            before = f.read()
        settings = json.loads(before)
        if not isinstance(settings, dict):
            raise ValueError("not a JSON object")
    except FileNotFoundError:
        before, settings = "", {}
    except ValueError as e:
        print("%s is not valid JSON (%s). Nothing was changed." % (path, e))
        return 2
    if args.action == "list":
        for name, where in HOOKS.items():
            on = any(ours(h, name) for groups in (settings.get("hooks") or {}).values()
                     for g in groups for h in g.get("hooks", []))
            print("%-10s %-24s %s" % ("installed" if on else "-", name, ", ".join(w[0] for w in where)))
        return 0
    unknown = [n for n in args.names if n not in HOOKS]
    if unknown or not args.names:
        print("name one or more hooks from: %s" % ", ".join(HOOKS))
        return 2
    for name in args.names:
        if args.action == "add":
            add(settings, name)
        elif not strip(settings, name):
            print("%s was not installed" % name)
    if args.action == "remove" and settings.get("hooks") == {}:
        del settings["hooks"]
    after = json.dumps(settings, ensure_ascii=False, indent=2) + "\n"
    if (json.loads(before) if before else {}) == settings:
        print("Nothing to change.")
        return 0
    if not args.apply:
        print(json.dumps({"hooks": settings.get("hooks", {})}, ensure_ascii=False, indent=2))
        print("\nThis is how \"hooks\" would look in %s. Nothing was written. Add --apply to write it." % path)
        return 0
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if before:
        backup = "%s.bak-%s" % (path, time.strftime("%Y%m%d-%H%M%S"))
        n = 1
        while os.path.exists(backup):   # two changes in one second keep two backups
            backup = "%s-%d" % (backup.split("-dup")[0] + "-dup", n)
            n += 1
        shutil.copy2(path, backup)
        print("Backup: %s" % backup)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(after)
    if before:
        shutil.copymode(path, tmp)
    os.replace(tmp, path)
    print("Done. Start a new Claude Code session; /hooks shows what is active.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
