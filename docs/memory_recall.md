# memory_recall: see your own notes before you start

Code: [`hooks/memory_recall.py`](../hooks/memory_recall.py). Event: `UserPromptSubmit`.

## The problem

The note about how backups rotate is on disk. The agent does not open it, because it does not know that it exists, and designs the rotation again.

## What it looks like

```console
$ python3 hooks/memory_recall.py --prompt "change how the backup rotation works"
[memory-recall] You may have worked on this before. Read these memory notes first:
  - backup-rotation.md (matched: backup, rotation)
```

As a hook it adds the same text to the context of the prompt. On an unrelated prompt it prints nothing.

The data is invented, the output is real.

## How it works

1. It reads every note in `~/.claude/projects/*/memory`, not only the current project.
2. A prompt word in the **file name** weighs most, in the name, description or first 600 characters less, deeper in the text least.
3. A single stray word deep in one note is ignored. It takes a file name hit or two independent words.
4. Words found in many notes are damped, technical YAML fields such as `type:` are not counted, and pasted text is not treated as the topic.
5. At most three names are shown.
6. From a long prompt only the 40 longest words are used, and it takes more shared words (up to four) to name a note. A pasted page shares two words with almost anything.

### Prompts in one language, notes in another

Make a JSON file that maps the start of a prompt word to words used in your notes, and point `MEMORY_RECALL_SYNONYMS` to it:

```json
{"резерв": ["backup"], "sauvegard": ["backup"]}
```

## Install and undo

```sh
python3 install.py add memory_recall             # shows the change, writes nothing
python3 install.py add memory_recall --apply     # writes it, keeps a backup of settings.json
python3 install.py remove memory_recall --apply  # takes out this hook only
```

## Limits

- It compares words, not meaning. "Archive schedule" does not find a note about backup rotation.
- In a large memory a word that sits in hundreds of notes is damped so much that even a note named after it can stay hidden. We saw this with 4,670 files: a prompt with one such word found nothing.
- It reads all notes on every prompt. With those 4,670 files one run took 0.75 to 1.02 s on a Mac Studio M4. There is no cache yet.
- It is noisy in a large memory. On 60 random prompts from our own sessions it named notes for 32, and many of those notes had nothing to do with the prompt. Treat the names as hints.
- Prompts in another language need a small file, see above.

[Back to the list](../README.md)
