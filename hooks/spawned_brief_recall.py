#!/usr/bin/env python3
"""UserPromptSubmit hook: do the recall FOR a session that another session started.

What it does: when the prompt is a brief written by another agent, takes the topic words of the
brief, searches your notes and memory once, and puts the matching files into the context.
Why: a spawned session gets a confident brief and starts building at once. Nobody tells it that
the same thing was built last week. If the search fails, it says so out loud: silence would read
as "nothing was found".

Input:  hook JSON on stdin (prompt, session_id). By hand: --prompt "text".
Output: hook JSON with additionalContext and a one-line status. Nothing for a human's prompt.
Never:  blocks a prompt, writes into your notes, calls a model or the network.

Settings (environment):
  BRIEF_MARKERS          text that marks a brief, separated by "|"
  BRIEF_RECALL_DIRS      folders to search, separated like PATH. Default: memory folders and ./docs
  BRIEF_RECALL_TIMEOUT   seconds for the search, default 2.5
  MEMORY_HOOKS_STATE   folder for small "already done" marks. Default: claude-memory-hooks in the temp folder
"""
import glob
import json
import os
import re
import sys
import tempfile
import time

MARKERS = ("Background (from the session that started this one)",)
MAX_KEYS, MAX_HITS, THIN_TASK = 8, 8, 3
MAX_BYTES = 1000000      # a bigger file is a dump, not a note
SKIP_DIRS = {".git", ".trash", ".obsidian", "node_modules", "__pycache__"}
STOP = set("""
session background started which should would could their there about these those other after before
please write create build check verify start finish report files folder project against using because
session's result results return first every without within
сессия сессии сессию задача задачи задачу работа работы только чтобы через потом который которая которые
сделай сделать найди проверь почини построй собери запусти покажи другой другая
""".split())


def is_brief(prompt):
    """Only briefs. A person's own prompt is served by memory_recall.py."""
    env = os.environ.get("BRIEF_MARKERS")
    return any(m in prompt for m in ([m for m in env.split("|") if m] if env else MARKERS))


def keywords(text):
    """Distinct topic words. File names and compound names come first: they are the most specific."""
    out = []
    for w in re.findall(r"[^\W\d_][\w.-]{4,}", text):
        w = w.lower().strip(".-_")
        if len(w) < 5 or w in STOP or re.search(r"\d{4}", w):
            continue   # dates and ids are not topics
        if re.match(r"[а-яё]", w) and len(w) > 7:
            w = w[:6]  # crude stem: Russian endings change, the first six letters do not
        if w not in out:
            out.append(w)
    return sorted(out, key=lambda k: (not re.search(r"[_.-]", k), -len(k)))


def brief_keywords(prompt):
    """Words of the "Task:" part. Background is used only when the task itself says too little."""
    head, sep, task = prompt.partition("\nTask:")
    if not sep:
        head, task = "", prompt
    for marker in MARKERS:
        head, task = head.replace(marker, " "), task.replace(marker, " ")
    keys = keywords(task)[:MAX_KEYS]
    if len(keys) < THIN_TASK:
        keys += [k for k in keywords(head) if k not in keys]
    return keys[:MAX_KEYS]


def search_dirs():
    """Configured folders, or the memory folders plus ./docs of the current project."""
    env = os.environ.get("BRIEF_RECALL_DIRS")
    if env:
        return [d for d in env.split(os.pathsep) if d]
    mem = os.environ.get("MEMORY_HOOKS_DIRS")
    dirs = mem.split(os.pathsep) if mem else sorted(
        glob.glob(os.path.join(os.path.expanduser("~"), ".claude", "projects", "*", "memory")))
    return dirs + [d for d in [os.path.join(os.getcwd(), "docs")] if os.path.isdir(d)]


def search(keys, dirs, timeout):
    """-> ({path: matched keys}, list of problems). Problems are reported, never swallowed."""
    deadline, hits, problems = time.monotonic() + timeout, {}, []
    for d in dirs:
        if not os.path.isdir(d):
            problems.append("folder not found: %s" % d)
            continue
        for root, sub, files in os.walk(d, onerror=lambda e: problems.append("not readable: %s" % e.filename)):
            sub[:] = sorted(s for s in sub if s not in SKIP_DIRS)
            for fn in sorted(files):
                if not fn.endswith(".md") or fn.upper().startswith("MEMORY"):
                    continue
                if time.monotonic() > deadline:
                    problems.append("stopped after %.1f s, not every folder was read" % timeout)
                    return hits, problems
                path = os.path.join(root, fn)
                try:
                    if os.path.getsize(path) > MAX_BYTES:
                        problems.append("skipped, too big: %s" % path)
                        continue
                    with open(path, encoding="utf-8", errors="replace") as f:
                        text = (fn + "\n" + f.read()).lower()
                except OSError as e:
                    problems.append("not readable: %s (%s)" % (path, e.strerror))
                    continue
                found = [k for k in keys if k in text]
                if found:
                    hits[path] = found
    return hits, problems


def once(sid):
    """One recall per session, even when two prompts arrive together."""
    folder = os.environ.get("MEMORY_HOOKS_STATE") or os.path.join(tempfile.gettempdir(), "claude-memory-hooks")
    os.makedirs(folder, exist_ok=True)
    try:
        with open(os.path.join(folder, "brief-%s.done" % re.sub(r"[^\w-]", "", sid)[:80]), "x"):
            return True
    except FileExistsError:
        return False


def recall(prompt):
    """-> (status line, block for the agent)."""
    keys = brief_keywords(prompt)
    dirs = search_dirs()
    hits, problems = {}, []
    if not keys:
        problems.append("the brief has no topic words")
    elif not dirs:
        problems.append("no folder to search")
    else:
        hits, problems = search(keys, dirs, float(os.environ.get("BRIEF_RECALL_TIMEOUT") or 2.5))
    need = min(2, len(keys))   # one shared word is a coincidence, unless the brief has only one
    best = sorted((-len(v), p) for p, v in hits.items() if len(v) >= need)[:MAX_HITS]
    lines = ["[brief-recall] Another session wrote this brief. Its topic was searched for you: %s." % ", ".join(keys)]
    if best:
        lines.append("Read these first and reuse what exists (file, matched words):")
        lines += ["  - %s  %d/%d" % (p, -n, len(keys)) for n, p in best]
    else:
        lines.append("No file matched. This does NOT prove the work is new: search in your own words before building.")
    if problems:
        lines.append("Search was incomplete: " + "; ".join(problems[:5]))
    return "brief-recall: %d file(s)%s" % (len(best), ", incomplete" if problems else ""), "\n".join(lines)


def main(argv):
    """Read the prompt, recall once, print."""
    plain = "--prompt" in argv
    if plain:
        prompt, sid = " ".join(argv[argv.index("--prompt") + 1:]), ""
    else:
        try:
            data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
            prompt, sid = data.get("prompt") or "", str(data.get("session_id") or "unknown")
        except (ValueError, AttributeError):
            return
    if not isinstance(prompt, str) or not is_brief(prompt):
        return
    try:
        if not plain and not once(sid):
            return
        status, block = recall(prompt)
    except Exception as e:   # the agent must learn that nobody searched
        status, block = "brief-recall: failed", "[brief-recall] The search failed (%s). Search yourself before building." % e
    if plain:
        print(block)
    else:
        print(json.dumps({"systemMessage": status, "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit", "additionalContext": block}}))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
    sys.exit(0)
