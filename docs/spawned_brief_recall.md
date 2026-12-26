# spawned_brief_recall: recall for a session that another session started

Code: [`hooks/spawned_brief_recall.py`](../hooks/spawned_brief_recall.py). Event: `UserPromptSubmit`.

## The problem

One session writes a brief and starts another. The brief sounds sure of itself, so the new session builds at once, sometimes the thing that was finished last week.

## What it looks like

```console
$ python3 hooks/spawned_brief_recall.py --prompt "Background (from the session that started this one): fewer alerts.
Task: Build a thermostat scheduler with quiet hours."
[brief-recall] Another session wrote this brief. Its topic was searched for you: thermostat, scheduler, quiet, hours.
Read these first and reuse what exists (file, matched words):
  - notes/memory/thermostat-scheduler.md  4/4
```

The data is invented, the output is real.

## How it works

It fires once per session and only on a prompt that carries a brief marker. Topic words come from the `Task:` part; the background is used only when the task is too short. Files that share at least two words are listed. When a folder is missing, locked or the time runs out, the text says that the search was incomplete.

## Install and undo

```sh
python3 install.py add spawned_brief_recall             # shows the change, writes nothing
python3 install.py add spawned_brief_recall --apply     # writes it, keeps a backup of settings.json
python3 install.py remove spawned_brief_recall --apply  # takes out this hook only
```

## Limits

- The default marker is the text that the Claude desktop app puts at the top of such a brief. For your own launcher set `BRIEF_MARKERS="first marker|second marker"`.
- By default it reads the memory folders and `./docs`. Add more with `BRIEF_RECALL_DIRS`.
- Words match as parts of other words, so short topics give extra hits.
- The search stops after 2.5 s (`BRIEF_RECALL_TIMEOUT`) and says so.

[Back to the list](../README.md)
