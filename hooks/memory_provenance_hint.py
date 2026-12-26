#!/usr/bin/env python3
"""PostToolUse hook: ask for the source of a new memory note.

What it does: when Claude writes a new memory note without saying where the fact came from and
how sure it is, asks it to add two header fields. Once per note and session.
Why: three weeks later a guess made by the model reads exactly like something you said.

The two fields, anywhere in the YAML header (Claude Code nests them under "metadata:"):
  source: "link, file, or person and date"
  confirmation: user | measured | external | inferred
     user = the person said it, measured = we checked it, external = someone else's claim,
     inferred = the model concluded it

Input:  hook JSON on stdin (session_id, tool_name, tool_input.file_path). Only Write is handled.
Output: hook JSON with additionalContext, or nothing.
Never:  blocks, edits the note, or checks that the source is true. Old notes, MEMORY*.md,
        hub-*.md and files starting with "_" are left alone.

Settings (environment):
  MEMORY_CONFIRMATION_KINDS  your own list, separated by commas
  MEMORY_HOOKS_STATE   folder for small "already done" marks. Default: claude-memory-hooks in the temp folder
"""
import json
import os
import re
import sys
import tempfile
import time

KINDS = "user,measured,external,inferred"
NEW_SEC = 3600


def is_new(data, path):
    """Did this Write create the note? Rewriting an old note does not make it new.

    Claude Code reports "create" or "update". Without that report the file's creation time decides;
    Linux does not offer one, and there a rewritten note counts as new.
    """
    result = data.get("tool_response")
    kind = result.get("type") if isinstance(result, dict) else None
    if kind in ("create", "update"):
        return kind == "create"
    st = os.stat(path)
    made = getattr(st, "st_birthtime", st.st_ctime if os.name == "nt" else None)
    return made is None or time.time() - made < NEW_SEC


def is_note(path):
    """An ordinary note in a folder named memory, not an index."""
    p = path.replace("\\", "/")
    name = p.rsplit("/", 1)[-1].lower()
    return "/memory/" in p and name.endswith(".md") and not name.startswith(("memory", "hub-", "_"))


def missing(text, kinds):
    """Names of the fields that are absent, empty or have an unknown value."""
    m = re.match(r"\ufeff?---\r?\n(.*?)\r?\n---", text, re.S)
    head = m.group(1) if m else ""

    def value(key):   # [ \t]* and not \s*: an empty field must not swallow the next line
        found = re.search(r"^[ \t]*%s[ \t]*:[ \t]*(.*?)[ \t\r]*$" % key, head, re.M)
        return found.group(1).strip("\"'").strip() if found else ""

    out = [] if value("source") else ["source"]
    return out if value("confirmation").lower() in kinds else out + ["confirmation"]


def asked_before(sid, path):
    """Remember that this session was asked about this note: repeating is nagging."""
    folder = os.environ.get("MEMORY_HOOKS_STATE") or os.path.join(tempfile.gettempdir(), "claude-memory-hooks")
    os.makedirs(folder, exist_ok=True)
    key = re.sub(r"[^\w.-]", "_", "%s-%s" % (sid[:36], os.path.basename(path)))[:150]
    try:
        with open(os.path.join(folder, "source-%s.done" % key), "x"):
            return False
    except FileExistsError:
        return True


def main():
    """Look at the note that was just written and ask for what it lacks."""
    data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    path = str((data.get("tool_input") or {}).get("file_path") or "")
    if data.get("tool_name") != "Write" or not is_note(path) or not os.path.isfile(path) or not is_new(data, path):
        return
    kinds = [k.strip().lower() for k in (os.environ.get("MEMORY_CONFIRMATION_KINDS") or KINDS).split(",")]
    with open(path, encoding="utf-8", errors="replace") as f:
        lacks = missing(f.read(), kinds)
    if not lacks or asked_before(str(data.get("session_id") or "unknown"), path):
        return
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": (
        "[memory-source] The new note %s has no valid %s. Add to its YAML header: "
        "source: \"link, file, or person and date\" and confirmation: %s. "
        "If you are not sure, write the weakest one. The note is saved, this is only a request."
        % (os.path.basename(path), " and ".join(lacks), " | ".join(kinds)))}}))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass   # a reminder has no right to disturb the write
    sys.exit(0)
