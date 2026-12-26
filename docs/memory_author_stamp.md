# memory_author_stamp: which session wrote this note

Code: [`hooks/memory_author_stamp.py`](../hooks/memory_author_stamp.py). Event: `PostToolUse` for `Write`. **This hook changes the note.**

## The problem

A strange note sits in the memory. Which conversation produced it, and what was said there?

## What it looks like

The header after Claude created the note:

```yaml
---
name: backup-rotation
description: nightly backup keeps seven copies
metadata:
  authored_by: "claude-code"
  originSessionId: "8c1d"
  type: project
---
```

`claude --resume <originSessionId>` opens that conversation, if its transcript is still on this computer.

The data is invented, the output is real.

## How it works

Only the YAML header of a newly created note is touched, and only when it names no author. The new text is written to a temporary file which then replaces the note in one step. If someone changed the note in between, the stamp is dropped. Line endings and the existing indent are kept.

## Install and undo

```sh
python3 install.py add memory_author_stamp             # shows the change, writes nothing
python3 install.py add memory_author_stamp --apply     # writes it, keeps a backup of settings.json
python3 install.py remove memory_author_stamp --apply  # takes out this hook only
```

## Limits

- The file now differs from what Claude wrote, so Claude may have to read it again before its next `Edit`.
- Notes without a YAML header, and headers with `metadata: {...}` on one line, are left alone.
- The computer name is not recorded unless you set `MEMORY_STAMP_HOST=1`.
- Removing the hook does not remove stamps. They are ordinary header lines and can be deleted by hand.

[Back to the list](../README.md)
