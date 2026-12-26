# memory_provenance_hint: who said that?

Code: [`hooks/memory_provenance_hint.py`](../hooks/memory_provenance_hint.py). Event: `PostToolUse` for `Write`.

## The problem

Three weeks later a guess made by the model reads exactly like something you said.

## What it looks like

After Claude writes a new note without a source, it gets this request:

```text
[memory-source] The new note backup-rotation.md has no valid source and confirmation. Add to its YAML header: source: "link, file, or person and date" and confirmation: user | measured | external | inferred. If you are not sure, write the weakest one. The note is saved, this is only a request.
```

A note that satisfies it:

```yaml
---
name: backup-rotation
description: nightly backup keeps seven copies
metadata:
  type: project
  source: "Dana, 3 May"
  confirmation: user
---
```

The data is invented, the output is real.

## How it works

It looks at a note that `Write` has just created, reads the YAML header and asks for the missing fields. One request per note and session. Old notes, indexes and drafts are left alone.

## Install and undo

```sh
python3 install.py add memory_provenance_hint             # shows the change, writes nothing
python3 install.py add memory_provenance_hint --apply     # writes it, keeps a backup of settings.json
python3 install.py remove memory_provenance_hint --apply  # takes out this hook only
```

## Limits

- It does not check whether the source is true.
- We do not know yet whether the two fields make later sessions more careful. Our own trial began on 23 December 2026 and has no result.
- It does not see notes created by a shell command.

[Back to the list](../README.md)
