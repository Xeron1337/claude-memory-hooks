# prior_art: does this already exist?

Code: [`tools/prior_art.py`](../tools/prior_art.py). A command, not a hook.

## The problem

The agent looked into one folder, found nothing, and wrote a second voice router. And a failure gets a new name each time, so the third case never looks like the third.

## What it looks like

```console
$ python3 tools/prior_art.py build --in kit "route voice notes"
    1 files    1 match  kit
       2/3  kit/voice_router.py
            Send voice notes to the right folder.
FOUND 1. Read them before you write a new one.

$ python3 tools/prior_art.py class --journal journal.md "sync job exit code zero but nothing delivered"
2 entries read, 1 similar
  4/6  line 1  - 2026-03-02 report job: exit code zero, mail not delivered
Similar words, not proof of the same cause. Read them before you write "first case".
```

Exit code 0 means nothing was found and every place was read, 3 means something was found, 2 means a place was not read or the call was wrong.

The data is invented, the output is real.

## How it works

`build` compares your words with file names (`voice_router` counts as two words) and with the first 3,000 characters of each script or note. It prints how many files were read in each place. `class` reads a markdown journal, one case per list item, heading or table row; in a journal of 20 cases or more it ignores words that stand in over a quarter of them.

To make an agent use it, add a line to your `CLAUDE.md`: "Before writing a new script run `python3 /path/to/tools/prior_art.py build <words>`".

## Undo

Nothing to undo: the tool only reads. Delete the clone when you do not need it.

## Limits

- Words, not meaning, and only the first six letters of each word.
- An older and larger version with hand-written failure families, in Russian, is in [second-brain-starter-kit](https://github.com/tonydzi/second-brain-starter-kit/blob/main/skills/five-whys/scripts/prior_art.py). This one is a small rewrite without them, so its `class` mode is weaker.

[Back to the list](../README.md)
