#!/usr/bin/env python3
"""prior_art.py: "does this already exist?" asked before you build it or call it new.

Two questions, one rule: say how much was searched, not only what was found.

  build WORDS...              look for a ready script, skill, hook or note
  class --journal FILE TEXT   look for earlier cases of the same failure in a markdown journal

Why: an agent that finds nothing in one folder says "there is no such tool" and writes a second
one. And a failure gets a new name each time, so the third case never looks like the third.

Output: matches, then the number of files read in each place.
Exit:   0 nothing found and every place was read, 3 found something, 2 bad call or a place was
        missing or unreadable, so "nothing" is not proven.
Never:  writes a file, calls a model or the network. The match is by words, not by meaning.

Places for "build": ./ by default for scripts, plus ~/.claude/{hooks,scripts,skills} and the memory
folders when they exist. Your own list: --in FOLDER (repeatable), which replaces the default.
--min-hits N sets how many words must match (default 2), --top N how many matches to print (default 5).
"""
import argparse
import glob
import os
import re
import sys

EXTS = (".py", ".sh", ".ps1", ".cmd", ".js", ".ts", ".md")
SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
HEAD = 3000          # a tool explains itself at the top; the rest of the file is noise
STOP = set("""
the and for with from this that into have has are was were not but its our your you make made using use new
script file tool code does when then than also only every after before
это как что для при или если чтобы файл скрипт класс случай
""".split())


def words(text):
    """Stems. "_" and "-" split names, or voice_router.py would be one word nobody types."""
    out = set()
    for w in re.findall(r"[^\W_]{3,}", text.lower()):
        if w not in STOP and not w.isdigit():
            out.add(w[:6])
    return out


def default_places():
    """Folders that exist on this computer and usually hold tools."""
    base = os.path.join(os.path.expanduser("~"), ".claude")
    places = [os.path.join(base, d) for d in ("hooks", "scripts", "skills")]
    places += sorted(glob.glob(os.path.join(base, "projects", "*", "memory")))
    return ["."] + [p for p in places if os.path.isdir(p)]


def scan(place, want, need):
    """-> (files read, [(matched, path, first line)], errors)."""
    read, hits, errors = 0, [], []
    for root, dirs, files in os.walk(place, onerror=lambda e: errors.append(str(e))):
        dirs[:] = sorted(d for d in dirs if d not in SKIP)
        for fn in sorted(files):
            if not fn.lower().endswith(EXTS):
                continue
            path = os.path.join(root, fn)
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    head = f.read(HEAD)
            except OSError as e:
                errors.append(str(e))
                continue
            read += 1
            # A skill is named by its folder: skills/<name>/SKILL.md
            name = words(fn + " " + (os.path.basename(root) if fn.upper() == "SKILL.MD" else ""))
            got = want & (name | words(head))
            if len(got) >= need:
                first = next((s.strip(" #\"'*/-") for s in head.splitlines()
                              if len(s.strip(" #\"'*/-")) > 15 and not s.startswith("#!")), "")
                hits.append((len(want & name), len(got), path, first[:100]))
    return read, sorted(hits, key=lambda h: (-h[0], -h[1], h[2])), errors


def cmd_build(args):
    """Look for a ready tool in every place."""
    want = words(" ".join(args.words))
    if not want:
        print("no usable words in the query")
        return 2
    need = min(args.min_hits, len(want))
    found, broken = 0, 0
    for place in args.places or default_places():
        if not os.path.isdir(place):
            print("NOT READ  %s (no such folder)" % place)
            broken += 1
            continue
        read, hits, errors = scan(place, want, need)
        found += len(hits)
        broken += bool(errors)
        print("%5d files  %3d match  %s%s" % (read, len(hits), place, "  ERRORS: %d" % len(errors) if errors else ""))
        for _, got, path, first in hits[:args.top]:
            print("       %d/%d  %s\n            %s" % (got, len(want), path, first))
        if len(hits) > args.top:
            print("       ... and %d more" % (len(hits) - args.top))
    if found:
        print("FOUND %d. Read them before you write a new one." % found)
        return 3
    print("NOT PROVEN: %d place(s) were not fully read." % broken if broken else
          "Nothing found in the places above. Notes and names in other words are not covered.")
    return 2 if broken else 0


def cmd_class(args):
    """Look for earlier cases of a failure, one journal entry per list item, heading or table row."""
    want = words(" ".join(args.words))
    try:
        with open(args.journal, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError as e:
        print("NOT READ  %s" % e)
        return 2
    if not want:
        print("no usable words in the query")
        return 2
    entries = [(i, s) for i, s in enumerate(lines, 1) if re.match(r"\s*(?:[-*|#]|\d+\.)", s) and re.search(r"\w", s)]
    # A word in every fourth entry is the journal's own template, not evidence of a shared cause.
    df = {w: sum(1 for _, s in entries if w in words(s)) for w in want}
    if len(entries) >= 20:
        want = {w for w in want if df[w] <= len(entries) / 4.0}
    need = min(args.min_hits, len(want)) or 1
    hits = sorted(((len(want & words(s)), i, s.strip()) for i, s in entries), key=lambda h: (-h[0], h[1]))
    hits = [h for h in hits if h[0] >= need]
    print("%d entries read, %d similar" % (len(entries), len(hits)))
    for got, i, s in hits[:args.top]:
        print("  %d/%d  line %d  %s" % (got, len(want), i, s[:160]))
    if hits:
        print("Similar words, not proof of the same cause. Read them before you write \"first case\".")
    return 3 if hits else 0


def main(argv=None):
    """Command line."""
    ap = argparse.ArgumentParser(description="Does this already exist?")
    sub = ap.add_subparsers(dest="cmd")
    b = sub.add_parser("build", help="look for a ready tool")
    b.add_argument("--in", dest="places", action="append", help="folder to search (repeatable)")
    c = sub.add_parser("class", help="look for earlier cases of a failure")
    c.add_argument("--journal", required=True, help="markdown file, one case per list item, heading or row")
    for p in (b, c):
        p.add_argument("--min-hits", type=int, default=2, help="shared words needed (default 2)")
        p.add_argument("--top", type=int, default=5, help="matches to print per place (default 5)")
        p.add_argument("words", nargs="+")
    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 2
    return cmd_build(args) if args.cmd == "build" else cmd_class(args)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
