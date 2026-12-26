#!/usr/bin/env python3
"""Stop and PreToolUse hook: do not ask the person what the memory already answers.

What it does: finds questions addressed to the person in Claude's last answer (Stop) or in the
AskUserQuestion tool (PreToolUse), compares their topic words with the name and description of
your "user" and "feedback" memory notes, and sends Claude back with the note when they match.
Why: recall hooks run when a prompt comes IN. The needless question is born on the way OUT, and
nothing stood there.

It lets a question through when
  - it is about money, deletion, secrets, or needs hands (a code from a phone, a QR code);
  - it offers a choice ("A or B?");
  - the same paragraph names a memory note or says "memory": recall was done, the doubt is meant;
  - it was already sent back once. The hook objects once and never loops.

Input:  hook JSON on stdin. By hand: --check "question".
Output: a block decision in hook JSON, or nothing. --check exits 3 on a match, 0 otherwise.
Never:  calls a model or the network, changes a note, blocks because of its own failure.
Languages: questions in English and Russian. The match is by words, not by meaning.

Settings (environment):
  MEMORY_HOOKS_DIRS   memory folders, separated like PATH. Default: ~/.claude/projects/*/memory
  MEMORY_HOOKS_STATE   folder for small "already done" marks. Default: claude-memory-hooks in the temp folder
"""
import glob
import hashlib
import json
import math
import os
import re
import sys
import tempfile

MAX_DF = 0.12        # in a big memory a word found in over 12% of notes says nothing
BIG = 40             # below this many notes frequencies are noise, every word counts
MIN_COVER = 0.4      # the note's title and description must cover this share of the question
TAIL = 4000000       # bytes of transcript to read from the end

YOU = re.compile(r"\b(?:you|your|yours)\b|\b(?:ты|тебя|тебе|тобой|тво\w+|вы|вас|вам|ваш\w*)\b|\b[а-яё]{3,}(?:ешь|ёшь|ишь)\b", re.I)
RISKY = re.compile(
    r"[$€£]\s?\d|\d\s?[$€£]|\b(?:pay\w*|paid|buy\w*|purchase\w*|budget|price|subscription|invoice|refund|"
    r"delet\w*|eras\w*|wip\w+|drop\s+table|secrets?|passwords?|tokens?|api\s?keys?|2fa|otp|qr|captcha|contract|"
    r"sign\s+the|one-time\s+code|sms)\b|"
    r"оплат|плат[её]ж|купи|покуп|подписк|деньг|денег|бюджет|удал|стереть|секрет|парол|токен|ключ|договор|код\s+из", re.I)
CHOICE = re.compile(r"\s(?:or|или|либо)\s(?!not\b|нет\b|не\s)", re.I)
RECALLED = re.compile(r"\bmemory\b|\[\[[^\]]+\]\]|\b[\w-]+\.md\b|\bпамят\w+", re.I)
STOP = set("""
you your yours are was were have has had did does done can could will would should shall may might must the and
for that this with what when where which who whom why how from into about still now already yet any some please
want need like know tell think sure okay let make get use there here them they their our ours just also ever
ты тебя тебе твой твоя твои вы вас вам ваш это как что где когда кто или если ещё еще уже сейчас нужно надо можно
хочешь знаешь скажи какой какая какие есть был была были быть для при про чтобы
""".split())


def memory_dirs():
    """Every memory folder: the answer is often filed under another project."""
    env = os.environ.get("MEMORY_HOOKS_DIRS")
    if env:
        return [d for d in env.split(os.pathsep) if d]
    return sorted(glob.glob(os.path.join(os.path.expanduser("~"), ".claude", "projects", "*", "memory")))


def stem(word):
    """Crude: long words lose their ending, so "travelling" meets "travels"."""
    word = word.lower()
    if re.match(r"[а-яё]", word):
        return word[:5]
    return word[:6] if len(word) > 6 else re.sub(r"(?:es|s)$", "", word) if len(word) > 4 else word


def stems(text):
    """Set of topic stems of a text."""
    return {stem(w) for w in re.findall(r"[^\W_]{3,}", text) if w.lower() not in STOP}


def load_notes():
    """[(path, title + description, stems of that zone, kind)] for every note.

    A note without a YAML header has an empty kind, so answer_for() never uses it as an answer.
    """
    out = []
    for d in memory_dirs():
        for path in sorted(glob.glob(os.path.join(glob.escape(d), "*.md"))):
            name = os.path.basename(path)[:-3]
            if name.upper().startswith("MEMORY"):
                continue
            try:
                with open(path, encoding="utf-8", errors="ignore") as f:
                    m = re.match(r"\ufeff?---\r?\n(.*?)\r?\n---", f.read(20000), re.S)
            except OSError:
                continue
            head = m.group(1) if m else ""
            field = lambda k: (re.findall(r"^[ \t]*%s:[ \t]*(.*?)[ \t\r]*$" % k, head, re.M) or [""])[0].strip("\"'")
            out.append((path, field("description"), stems(name.replace("-", " ").replace("_", " ") + " "
                                                          + field("description")), field("type").lower()))
    return out


def answer_for(question, notes):
    """The note that answers the question: (path, description), or None."""
    want = stems(question)
    n = len(notes)
    df = {s: sum(1 for note in notes if s in note[2]) for s in want}
    if n >= BIG:
        want = {s for s in want if df[s] <= MAX_DF * n}
    weight = {s: math.log((n + 1.0) / (df[s] + 1)) + 1 for s in want}
    best = None
    for path, desc, zone, kind in notes:
        # Only notes about the person or their standing orders can answer a question to them.
        hit = want & zone
        if kind not in ("user", "feedback") or len(hit) < 2:
            continue
        cover = sum(weight[s] for s in hit) / sum(weight.values())
        if cover >= MIN_COVER and (best is None or cover > best[0]):
            best = (cover, path, desc)
    return best[1:] if best else None


def questions(text):
    """[(question, its paragraph)] addressed to the person. Code and quotes are not speech."""
    text = re.sub(r"```.*?(?:```|\Z)|`[^`\n]*`", " ", text, flags=re.S)
    out = []
    for para in re.split(r"\n\s*\n", text):
        para = "\n".join(s for s in para.splitlines() if not s.lstrip().startswith((">", "|")))
        for q in re.findall(r"[^.!?\n]*\?", para):
            if YOU.search(q):
                out.append((q.strip(), para))
    return out


def find_needless(pairs, notes=None):
    """First question that memory answers: (question, path, description), or None."""
    for q, para in pairs:
        if RISKY.search(para) or CHOICE.search(q) or RECALLED.search(para):
            continue
        notes = load_notes() if notes is None else notes
        hit = answer_for(q, notes)
        if hit:
            return (q,) + hit
    return None


def last_answer(path):
    """Text of the last assistant turn: everything after the last message typed by the person."""
    with open(path, "rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - TAIL))
        lines = f.read().decode("utf-8", "ignore").splitlines()
    out = []
    for line in reversed(lines):
        try:
            event = json.loads(line)
        except ValueError:
            continue   # the first line may be cut in half
        if not isinstance(event, dict) or event.get("isSidechain"):
            continue
        content = (event.get("message") or {}).get("content")
        blocks = content if isinstance(content, list) else [{"type": "text", "text": content or ""}]
        text = "\n".join(b.get("text") or "" for b in blocks if isinstance(b, dict) and b.get("type") == "text")
        if event.get("type") == "user" and text:
            break
        if event.get("type") == "assistant" and text:
            out.append(text)
    return "\n\n".join(reversed(out))


def objected_before(sid, question):
    """One objection per question and session, so a deliberate repeat always gets through."""
    folder = os.environ.get("MEMORY_HOOKS_STATE") or os.path.join(tempfile.gettempdir(), "claude-memory-hooks")
    os.makedirs(folder, exist_ok=True)
    key = hashlib.sha256(("%s\n%s" % (sid, question)).encode("utf-8")).hexdigest()[:24]
    try:
        with open(os.path.join(folder, "ask-%s.done" % key), "x"):
            return False
    except FileExistsError:
        return True


def message(hit):
    """What Claude reads."""
    return ("[ask-recall] Your memory already covers this question.\n  question: %s\n  note: %s\n  it says: %s\n"
            "Open the note and act on it. If it may be out of date, ask again and say so, naming the note."
            % (hit[0][:200], hit[1], hit[2][:300]))


def main(argv):
    """Route the event: a question tool, the end of a turn, or a manual check."""
    if "--check" in argv:
        q = " ".join(argv[argv.index("--check") + 1:])
        hit = find_needless([(q, q)])
        print(message(hit) if hit else "pass")
        return 3 if hit else 0
    data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    sid = str(data.get("session_id") or "")
    if data.get("hook_event_name") == "PreToolUse":
        if data.get("tool_name") != "AskUserQuestion":
            return 0
        asked = [str(q.get("question") or "") for q in (data.get("tool_input") or {}).get("questions") or []]
        hit = find_needless([(q, q) for q in asked])
        if hit and not objected_before(sid, hit[0]):
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                     "permissionDecisionReason": message(hit)}}))
        return 0
    if data.get("stop_hook_active"):
        return 0   # Claude is already answering our objection
    # The transcript is written with a delay and may lack this very answer, so the event's own copy goes first.
    text = data.get("last_assistant_message") or last_answer(data["transcript_path"])
    hit = find_needless(questions(text))
    if hit and not objected_before(sid, hit[0]):
        print(json.dumps({"decision": "block", "reason": message(hit)}))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        code = main(sys.argv[1:])
    except Exception:
        code = 0   # its own failure never blocks the person
    sys.exit(code)
