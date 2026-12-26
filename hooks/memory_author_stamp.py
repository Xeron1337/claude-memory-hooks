#!/usr/bin/env python3
"""PostToolUse hook: write into a new memory note which session created it.

What it does: adds authored_by, and originSessionId when it is missing, to the "metadata:" block
of a note that was just created. With the session id you can open the transcript and see why the
note says what it says.
Why: among hundreds of notes nobody can tell which conversation produced a strange one.

THIS HOOK CHANGES YOUR FILE. It touches only the YAML header, only of a note in a folder named
memory, only when no author is there yet, and it swaps the file atomically.
A note without a YAML header is left alone.

Input:  hook JSON on stdin (session_id, tool_name, tool_input.file_path).
        Only Write is handled: correcting a note with Edit does not make you its author.
Output: nothing. Always exit 0.
Side effect: the file differs from what Claude wrote, so Claude may have to read it before its next Edit.
Blind spot: notes created by a shell command.

Settings (environment):
  MEMORY_STAMP_AUTHOR   text for authored_by, default claude-code
  MEMORY_STAMP_HOST=1   also record the computer name (off: notes are often shared)
"""
import json
import os
import re
import socket
import sys
import time

NEW_SEC = 600
AUTHOR_KEYS = ("authored_by", "author", "origin")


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
    """An ordinary note in a folder named memory, not the index."""
    p = path.replace("\\", "/")
    name = p.rsplit("/", 1)[-1].lower()
    return "/memory/" in p and name.endswith(".md") and not name.startswith("memory")


def stamped(text, session, author, host=""):
    """Return the text with the stamp, or None when nothing should change."""
    m = re.match(r"(\ufeff?---\r?\n)(.*?)(\r?\n---)", text, re.S)
    if not m:
        return None
    head, nl = m.group(2), "\r\n" if "\r\n" in m.group(1) else "\n"
    has = lambda key: re.search(r"^[ \t]*%s[ \t]*:[ \t]*\S" % key, head, re.M | re.I)
    if any(has(k) for k in AUTHOR_KEYS):
        return None
    lines = head.split(nl)
    at = next((i for i, s in enumerate(lines) if re.match(r"metadata:\s*$", s)), None)
    if at is None:
        if any(s.startswith("metadata:") for s in lines):
            return None   # metadata: {...} on one line: adding under it would break the YAML
        lines.append("metadata:")
        at = len(lines) - 1
    # Use the indent the block already has; two different indents in one block are invalid YAML.
    nested = re.match(r"([ \t]+)\S", lines[at + 1]) if at + 1 < len(lines) else None
    pad = nested.group(1) if nested else "  "
    quote = lambda v: json.dumps(v, ensure_ascii=False)
    add = [pad + "authored_by: " + quote(author)]
    if session and not has("originSessionId"):
        add.append(pad + "originSessionId: " + quote(session))
    if host:
        add.append(pad + "machine: " + quote(host))
    lines[at + 1:at + 1] = add
    return text[:m.start(2)] + nl.join(lines) + text[m.end(2):]


def main():
    """Stamp the note named in the hook event."""
    data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    path = str((data.get("tool_input") or {}).get("file_path") or "")
    if data.get("tool_name") != "Write" or not is_note(path) or not os.path.isfile(path) or not is_new(data, path):
        return
    path = os.path.realpath(path)   # replacing a symlink would cut it off from its target
    with open(path, encoding="utf-8", newline="") as f:   # newline="": keep CRLF as it is
        before = f.read()
    after = stamped(before, str(data.get("session_id") or ""),
                    os.environ.get("MEMORY_STAMP_AUTHOR") or "claude-code",
                    socket.gethostname() if os.environ.get("MEMORY_STAMP_HOST") == "1" else "")
    if after is None:
        return
    tmp = "%s.%d.tmp" % (path, os.getpid())
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(after)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, os.stat(path).st_mode & 0o777)
        with open(path, encoding="utf-8", newline="") as f:
            if f.read() != before:
                return   # somebody wrote to it meanwhile: their text wins, the stamp can wait
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass   # no stamp is better than a disturbed write
    sys.exit(0)
