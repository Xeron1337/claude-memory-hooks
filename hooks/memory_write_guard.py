#!/usr/bin/env python3
"""PreToolUse hook: one session at a time edits MEMORY.md or CLAUDE.md.

What it does: the first session that edits a guarded file gets a short lease on it. Another
session that tries to edit the same file while the lease is alive is refused and told who holds it.
Every further edit renews the lease; it ends by itself a few minutes after the last one.
Why: two sessions read the same index, both write it, and the second one silently deletes the
lines of the first. With a synced folder you get "sync-conflict" copies instead.

Input:  hook JSON on stdin (session_id, tool_name, tool_input) for Write, Edit or MultiEdit.
Output: exit 0 = allowed, exit 2 = blocked with the holder on stderr.
Writes: only small JSON lease files in its own folder, never your notes.
Never:  blocks because of its own failure: no session id, unreadable folder, any error = allowed.
Blind spots: shell writes; two machines, unless MEMORY_LEASE_DIR is on a disk both really share.
A folder that syncs with a delay narrows the window between machines but does not close it.

Settings (environment):
  MEMORY_LEASE_DIR      default ~/.claude/state/memory-leases
  MEMORY_LEASE_SEC      default 240
  MEMORY_GUARDED_FILES  file names separated by commas, default MEMORY.md,CLAUDE.md
  MEMORY_GUARD_OFF=1    let everything through
"""
import hashlib
import json
import os
import socket
import sys
import time

MUTEX_STALE = 10   # a hook killed inside the short critical section must not lock the file forever


def lease_path(target):
    """One lease per real file: symlinks and letter case (on Windows) lead to the same lease."""
    real = os.path.normcase(os.path.realpath(os.path.expanduser(target)))
    folder = os.environ.get("MEMORY_LEASE_DIR") or os.path.join(
        os.path.expanduser("~"), ".claude", "state", "memory-leases")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "%s-%s.json" % (os.path.basename(real), hashlib.sha256(real.encode()).hexdigest()[:16]))


def lock(path):
    """Tiny mutex around "read the lease, then write it". False = could not get it in a second."""
    for _ in range(50):
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return True
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(path) > MUTEX_STALE:
                    os.remove(path)
                    continue
            except OSError:
                pass
        except PermissionError:
            pass   # Windows: the other process is deleting it right now
        time.sleep(0.02)
    return False


def acquire(target, session, now=None):
    """Take or renew the lease. -> None when allowed, or the lease of the other session."""
    now = time.time() if now is None else now
    ttl = float(os.environ.get("MEMORY_LEASE_SEC") or 240)
    path = lease_path(target)
    mutex = path + ".lock"
    if not lock(mutex):
        return None   # fail open
    try:
        try:
            with open(path, encoding="utf-8") as f:
                held = json.load(f)
            alive = float(held["until"]) > now
        except (OSError, ValueError, KeyError, TypeError):
            held, alive = {}, False
        me = {"session": session, "host": socket.gethostname()}
        if alive and (held.get("session"), held.get("host")) != (me["session"], me["host"]):
            return held
        me.update(file=os.path.basename(target), until=now + ttl)
        tmp = "%s.%d.tmp" % (path, os.getpid())
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(me, f)
        os.replace(tmp, path)
        return None
    finally:
        try:
            os.remove(mutex)
        except OSError:
            pass


def main():
    """Allow the holder, refuse everybody else."""
    if os.environ.get("MEMORY_GUARD_OFF") == "1":
        return 0
    data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    target = (data.get("tool_input") or {}).get("file_path") or ""
    session = str(data.get("session_id") or "")
    guarded = (os.environ.get("MEMORY_GUARDED_FILES") or "MEMORY.md,CLAUDE.md").lower().split(",")
    name = target.replace("\\", "/").rsplit("/", 1)[-1]
    if data.get("tool_name") not in ("Write", "Edit", "MultiEdit") or not session \
            or name.lower() not in [g.strip() for g in guarded]:
        return 0
    held = acquire(target, session)
    if held is None:
        return 0
    sys.stderr.write(
        "memory-write-guard: %s is being edited by session %s on %s. Lease ends in %d s unless renewed.\n"
        "Wait, then READ THE FILE AGAIN before editing: the text you remember is probably out of date.\n"
        % (name, str(held.get("session"))[:12], held.get("host"), max(1, held["until"] - time.time())))
    return 2


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        code = 0   # a guard that stops all editing is worse than the conflict it prevents
    sys.exit(code)
