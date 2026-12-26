# surface_sweep: before you say it is gone

Code: [`tools/surface_sweep.py`](../tools/surface_sweep.py). A command, not a hook.

## The problem

The agent looks into one file and reports that the thing is lost. "Check everywhere" does not help, because the agent itself decides what everywhere is.

## What it looks like

You write the list once, in `places.json`:

```json
{"notes": {"places": [["index", "notes/memory/MEMORY.md"], ["archive", "arch"]],
           "live": [["cloud recorder", "open the app and search"]]}}
```

```console
$ python3 tools/surface_sweep.py --config places.json notes passport
empty     index                1 file(s) read, 0 skipped  notes/memory/MEMORY.md
empty     archive              1 file(s) read, 0 skipped  arch
NOT ASKED cloud recorder       how: open the app and search
NOT PROVEN: 1 source(s) were not read or not asked. Do not say it is gone.

$ python3 tools/surface_sweep.py --config places.json --asked "cloud recorder=searched, 0 hits" notes passport
empty     index                1 file(s) read, 0 skipped  notes/memory/MEMORY.md
empty     archive              1 file(s) read, 0 skipped  arch
asked     cloud recorder       searched, 0 hits
ABSENT: every listed place was read and is empty.
```

Exit code 0 means found, 1 means absent everywhere, 2 means not proven.

The data is invented, the output is real.

## How it works

`places` are files or folders the tool reads itself. `live` are sources it cannot read, such as a cloud app or an inbox. An empty result counts as proof only when every place was read and every live source was asked. Backup copies (`*.bak`, `*.sync-conflict*`) are skipped and counted, because a copy shows what was there, not what is.

## Undo

Nothing to undo: the tool only reads. Delete the clone when you do not need it.

## Limits

- It searches exact text, ignoring case. Try each spelling.
- `--asked` is taken on trust.
- Pictures, PDF, audio, archives and databases are matched by file name only.
- It knows only the places you listed.

[Back to the list](../README.md)
