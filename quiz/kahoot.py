# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Read a Kahoot .xlsx into the QuizIt quiz-file shape. Standard library only.

Two layouts are recognised by their column headings:
  * the report downloaded after a game (its raw data sheet: one row per player
    per question, "Correct Answers" holds the answer text), and
  * Kahoot's spreadsheet template ("Correct answer(s)" holds answer numbers).
QuizIt questions have one correct answer and at most 4 choices, so anything else
is skipped and reported rather than changed.
"""
import io
import posixpath
import re
import zipfile
from xml.etree import ElementTree

from . import bank, config, quizzes

MAX_PART = 20 * 1024 * 1024         # unpacked size of one part (zip bomb guard)
MIN_SECONDS, MAX_SECONDS = 5, 120
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def _xml(z, name):
    if z.getinfo(name).file_size > MAX_PART:
        raise quizzes.QuizError("That spreadsheet is too big.")
    data = z.read(name)
    if b"<!DOCTYPE" in data:
        raise quizzes.QuizError("That spreadsheet could not be read.")
    return ElementTree.fromstring(data)


def _text(node):
    """All the text of a cell string, ignoring phonetic guides."""
    parts = node.findall(f"{NS}t") + node.findall(f"{NS}r/{NS}t")
    return "".join(p.text or "" for p in parts)


def _column(ref):
    n = 0
    for ch in re.match(r"[A-Z]*", ref).group():
        n = n * 26 + ord(ch) - 64
    return n - 1


def _value(cell, shared):
    kind = cell.get("t")
    if kind == "inlineStr":
        node = cell.find(f"{NS}is")
        return _text(node).strip() if node is not None else ""
    v = cell.findtext(f"{NS}v") or ""
    if kind == "s":
        return shared[int(v)].strip()
    if kind == "b":
        return "True" if v == "1" else "False"
    if kind in (None, "n") and v:
        number = float(v)
        return str(int(number)) if number.is_integer() else str(round(number, 10))
    return v.strip()


def sheets(data):
    """[rows] for each sheet; a row is {column index: text}."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            shared = [_text(si) for si in _xml(z, "xl/sharedStrings.xml")]
        targets = {r.get("Id"): r.get("Target")
                   for r in _xml(z, "xl/_rels/workbook.xml.rels")}
        out = []
        for sheet in _xml(z, "xl/workbook.xml").iter(f"{NS}sheet"):
            target = targets[sheet.get(REL)]
            path = (target.lstrip("/") if target.startswith("/")
                    else posixpath.join("xl", target))
            rows = []
            for row in _xml(z, path).iter(f"{NS}row"):
                cells = {}
                for i, cell in enumerate(row.findall(f"{NS}c")):
                    ref = cell.get("r")
                    cells[_column(ref) if ref else i] = _value(cell, shared)
                rows.append(cells)
            out.append(rows)
        return out


def _header(row):
    """Column numbers if this row is a question table heading, else None."""
    cols = {"answers": {}}
    for i, value in row.items():
        h = " ".join(value.lower().split())
        answer = re.match(r"answer (\d)\b", h)
        if answer:
            cols["answers"][int(answer.group(1))] = i
        elif h.startswith("correct answer"):
            cols["correct"] = i
            cols["by_number"] = h.startswith("correct answer(s)")
        elif h.startswith(("time limit", "time allotted")):
            cols["seconds"] = i
        elif h == "question number":
            cols["number"] = i
        elif h == "question" or h.startswith("question -"):
            cols["question"] = i
    ok = "question" in cols and "correct" in cols and len(cols["answers"]) >= 2
    return cols if ok else None


def _question(row, cols):
    """One QuizIt question from a table row, or raise ValueError saying why not."""
    text = row.get(cols["question"], "")
    answers = [(n, row.get(i, "")) for n, i in sorted(cols["answers"].items())]
    answers = [(n, a) for n, a in answers if a]
    marked = row.get(cols["correct"], "")
    if not marked:
        raise ValueError("no correct answer (a poll or survey?)")
    if cols["by_number"]:
        wanted = [p.strip() for p in marked.split(",") if p.strip()]
        right = [a for n, a in answers if str(n) in wanted]
        if len(wanted) > 1:
            raise ValueError("more than one correct answer")
    else:
        right = [a for _, a in answers if a.casefold() == marked.casefold()][:1]
    if not right:
        raise ValueError("more than one correct answer, or it is not in the choices")
    wrong = [a for _, a in answers if a != right[0]]
    if len(wrong) > config.MAX_WRONG:
        raise ValueError(f"more than {config.MAX_CHOICES} choices")
    try:
        text, correct, wrong = bank._clean(text, right[0], wrong)
    except bank.BankError as e:
        raise ValueError(str(e)) from None
    try:
        seconds = int(float(row.get(cols.get("seconds"), "")))
    except ValueError:
        seconds = config.SECONDS_PER_QUESTION
    return {"text": text, "correct": correct, "wrong": wrong, "topic": "",
            "seconds": min(MAX_SECONDS, max(MIN_SECONDS, seconds))}


def _title(books):
    for rows in books:
        if rows:
            first = next(iter(rows[0].values()), "")
            if first and not _header(rows[0]):
                return first
    return ""


def read(data, fallback_name):
    """(quiz dict for transfer.import_quiz, ["Question 3: why it was skipped"])."""
    try:
        books = sheets(data)
    except quizzes.QuizError:
        raise
    except Exception:
        raise quizzes.QuizError("That is not a readable .xlsx file.") from None

    found, seen = None, set()
    questions, skipped = [], []
    for rows in books:
        cols = None
        for row in rows:
            if cols is None:
                cols = _header(row)
                continue
            text = row.get(cols["question"], "")
            if not text:
                continue
            key = (row.get(cols.get("number"), ""), text)
            if key in seen:                  # one row per player in a report
                continue
            seen.add(key)
            try:
                questions.append(_question(row, cols))
            except ValueError as e:
                skipped.append(f"Question {len(seen)}: {e}")
        if cols:
            found = cols
            break                            # one question table is enough
    if not found:
        raise quizzes.QuizError(
            "No Kahoot question table found. Use the report downloaded from Kahoot "
            "(.xlsx) or a filled-in Kahoot spreadsheet template.")
    if not questions:
        raise quizzes.QuizError("No question could be imported. " + "; ".join(skipped[:5]))
    name = fallback_name.strip() or _title(books) or "Kahoot quiz"
    return ({"format": "quizit.quiz", "version": 1,
             "name": name[:quizzes.MAX_NAME].strip(), "questions": questions}, skipped)
