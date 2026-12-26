# memory_write_guard: one editor at a time

Code: [`hooks/memory_write_guard.py`](../hooks/memory_write_guard.py). Event: `PreToolUse` for `Write`, `Edit`, `MultiEdit`.

## The problem

Two sessions read `MEMORY.md`, both write it, and the second one deletes the lines of the first without a word.

## What it looks like

Session one edits the file. Session two tries a moment later:

```text
memory-write-guard: MEMORY.md is being edited by session session-one on my-laptop. Lease ends in 239 s unless renewed.
Wait, then READ THE FILE AGAIN before editing: the text you remember is probably out of date.
```

The data is invented, the output is real.

## How it works

The first edit creates a small lease file outside your notes. Each further edit by the same session renews it for 240 s. Everyone else is refused with exit code 2 until it runs out. A lock around the lease makes sure that of eight sessions starting at once exactly one wins; that case is in the tests.

## Install and undo

```sh
python3 install.py add memory_write_guard             # shows the change, writes nothing
python3 install.py add memory_write_guard --apply     # writes it, keeps a backup of settings.json
python3 install.py remove memory_write_guard --apply  # takes out this hook only
```

## Limits

- Two computers are protected only when `MEMORY_LEASE_DIR` is on a disk that both really share. A folder that syncs with a delay narrows the window but does not close it.
- Shell writes are not seen.
- There is no "I am done" signal: the others wait until the lease ends.
- If the hook itself fails, the edit is allowed.
- Guarded names are `MEMORY.md` and `CLAUDE.md`. Change them with `MEMORY_GUARDED_FILES`. `MEMORY_GUARD_OFF=1` switches the guard off.

[Back to the list](../README.md)
