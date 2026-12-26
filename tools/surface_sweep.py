#!/usr/bin/env python3
"""surface_sweep.py: before you say "it is gone", look in every place it can live.

You describe once, in a JSON file, where each kind of thing is kept. The tool searches all of
those places for the text and says "absent" only when every one was read and empty.
Why: an agent looks into one file, finds nothing and reports that the thing is lost. Asking it to
"check everywhere" does not help, because it decides itself what everywhere is. Here the list
belongs to you.

Config:
  {"notes": {"places": [["index", "~/notes/MEMORY.md"], ["archive", "~/notes/archive"]],
             "live":   [["cloud recorder", "open the app and search there"]]}}
"places" are files or folders. "live" are sources this tool cannot read (a cloud, an inbox). Until
you say that you asked them, an empty result stays unproven:  --asked "cloud recorder=searched, 0 hits"

Usage:  surface_sweep.py --config FILE KIND TEXT...      surface_sweep.py --config FILE --list
Exit:   0 found, 1 absent in every place, 2 not proven or bad call.
Never:  writes a file, calls a model or the network. It searches exact text, ignoring case.
"""
import argparse
import json
import os
import re
import sys

SKIP = {".git", ".trash", ".stversions", "node_modules", "__pycache__"}
COPY = re.compile(r"\.bak\b|~$|\.sync-conflict", re.I)   # a copy proves the past, not the present
BINARY = (".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".gz", ".mp3", ".mp4", ".m4a", ".wav", ".db", ".sqlite", ".pyc")


def scan_file(path, needle):
    """Lines that contain the text, as path:line."""
    with open(path, encoding="utf-8", errors="replace") as f:
        return ["%s:%d" % (path, i) for i, line in enumerate(f, 1) if needle in line.lower()]


def scan_place(path, needle):
    """-> (hits, files read, problems, files skipped)."""
    if not os.path.exists(path):
        return [], 0, ["does not exist"], 0
    hits, read, problems, skipped = [], 0, [], 0
    files = [path] if os.path.isfile(path) else []
    if not files:
        for root, dirs, names in os.walk(path, onerror=lambda e: problems.append(str(e))):
            dirs[:] = sorted(d for d in dirs if d not in SKIP)
            files += [os.path.join(root, n) for n in sorted(names)]
    for p in files:
        if COPY.search(os.path.basename(p)):
            skipped += 1
            continue
        if needle in os.path.basename(p).lower():
            hits.append(p)
        if p.lower().endswith(BINARY):
            skipped += 1
            continue
        try:
            hits += scan_file(p, needle)
            read += 1
        except OSError as e:
            problems.append(str(e))
    return hits, read, problems, skipped


def load_config(path):
    """Read and check the config; a typo must not turn into an empty, "proven" search."""
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    if not isinstance(cfg, dict) or not cfg:
        raise ValueError("the config must be an object with at least one kind")
    for kind, c in cfg.items():
        if not isinstance(c, dict) or not c.get("places"):
            raise ValueError("kind %r has no places" % kind)
        for pair in c["places"] + c.get("live", []):
            if not isinstance(pair, list) or len(pair) != 2:
                raise ValueError("kind %r: every entry must be [name, text]" % kind)
    return cfg


def main(argv=None):
    """Command line."""
    ap = argparse.ArgumentParser(description="Search every place a thing can live.")
    ap.add_argument("--config", required=True)
    ap.add_argument("--list", action="store_true", help="show kinds and places")
    ap.add_argument("--asked", action="append", default=[], metavar="SOURCE=RESULT")
    ap.add_argument("kind", nargs="?")
    ap.add_argument("text", nargs="*")
    args = ap.parse_intermixed_args(argv)   # flags may stand before or after the names
    try:
        cfg = load_config(args.config)
    except (OSError, ValueError) as e:
        print("config: %s" % e)
        return 2
    if args.list:
        for kind, c in cfg.items():
            print(kind)
            for name, path in c["places"]:
                print("  %-20s %s" % (name, path))
            for name, how in c.get("live", []):
                print("  %-20s live: %s" % (name, how))
        return 0
    needle = " ".join(args.text).lower().strip()
    if args.kind not in cfg or not needle:
        print("give a kind (%s) and the text to look for" % ", ".join(cfg))
        return 2
    found, unproven = 0, 0
    for name, path in cfg[args.kind]["places"]:
        full = os.path.expandvars(os.path.expanduser(path))
        hits, read, problems, skipped = scan_place(full, needle)
        found += len(hits)
        unproven += bool(problems)
        state = "FOUND" if hits else "NOT READ" if problems else "empty"
        print("%-9s %-20s %d file(s) read, %d skipped  %s" % (state, name, read, skipped, path))
        for h in hits[:4]:
            print("            %s" % h)
        if len(hits) > 4:
            print("            ... and %d more" % (len(hits) - 4))
        for p in problems[:3]:
            print("            problem: %s" % p)
    asked = {k.strip().lower(): v.strip() for k, sep, v in (a.partition("=") for a in args.asked) if v.strip()}
    for name, how in cfg[args.kind].get("live", []):
        answer = asked.get(name.lower())
        unproven += not answer
        print("%-9s %-20s %s" % ("asked" if answer else "NOT ASKED", name, answer or "how: " + how))
    if found:
        print("FOUND: %d place(s) in text or file names." % found)
        return 0
    if unproven:
        print("NOT PROVEN: %d source(s) were not read or not asked. Do not say it is gone." % unproven)
        return 2
    print("ABSENT: every listed place was read and is empty.")
    return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
