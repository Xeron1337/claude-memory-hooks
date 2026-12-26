# memory_write_gate: no essays in the index

Code: [`hooks/memory_write_gate.py`](../hooks/memory_write_gate.py). Event: `PreToolUse` for `Write`, `Edit`, `MultiEdit`.

## The problem

The index is loaded into every session and is cut off when it grows too big. One long line does no harm. In our setup about six arrived each day.

## What it looks like

```text
memory-write-gate: blocked, 1 new index line(s) over 150 characters.
  188 characters: - [Backup](backup-rotation.md) - we discussed the rotation at length and agreed on seven c...
Move the detail into the note itself. Keep the line as: - [Title](file.md) - when to open it.
Then repeat the edit with the same tool. Do not append through the shell: that skips this check.
```

Claude reads this text, shortens the line and tries again.

The data is invented, the output is real.

## How it works

The hook works out how the file would look after the edit and compares it with the file on disk. Only lines that this edit makes too long are blocked, so an index that already has long lines can still be edited.

## Install and undo

```sh
python3 install.py add memory_write_gate             # shows the change, writes nothing
python3 install.py add memory_write_gate --apply     # writes it, keeps a backup of settings.json
python3 install.py remove memory_write_gate --apply  # takes out this hook only
```

## Limits

- A shell command (`echo >> MEMORY.md`) does not pass through `Write` or `Edit` and is not seen.
- It checks the length of each line, not the size of the whole file.
- Only lines that start with `- [` are checked. Change the limit with `MEMORY_LINE_MAX`.
- If the hook itself fails, the edit is allowed.

[Back to the list](../README.md)
