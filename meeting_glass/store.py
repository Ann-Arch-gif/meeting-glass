"""SQLite storage. The overlay and the Claude Desktop connector both use this file.

A question is: open -> answering -> answered (or skipped).
"""

import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime

from meeting_glass import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS meetings(
    id INTEGER PRIMARY KEY, title TEXT, started REAL, ended REAL);
CREATE TABLE IF NOT EXISTS lines(
    id INTEGER PRIMARY KEY, meeting_id INTEGER, ts REAL, speaker TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS questions(
    id INTEGER PRIMARY KEY, meeting_id INTEGER, ts REAL, speaker TEXT, text TEXT,
    status TEXT DEFAULT 'open', answer TEXT DEFAULT '', answered_by TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS lines_m ON lines(meeting_id, ts);
CREATE INDEX IF NOT EXISTS questions_m ON questions(meeting_id, id);
"""


@contextmanager
def _db():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(config.DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        with con:  # commit on success, roll back on error
            yield con
    finally:
        con.close()


def init() -> None:
    with _db() as c:
        c.executescript(SCHEMA)


def _rows(sql: str, args=()) -> list[dict]:
    with _db() as c:
        return [dict(r) for r in c.execute(sql, args)]


def _run(sql: str, args=()) -> sqlite3.Cursor:
    with _db() as c:
        return c.execute(sql, args)


# ----- meetings
def start_meeting(title: str = "") -> int:
    now = time.time()
    title = title or datetime.fromtimestamp(now).strftime("Meeting %Y-%m-%d %H:%M")
    return _run("INSERT INTO meetings(title, started) VALUES(?,?)", (title, now)).lastrowid


def end_meeting(mid: int) -> None:
    _run("UPDATE meetings SET ended=? WHERE id=? AND ended IS NULL", (time.time(), mid))


def drop_if_empty(mid: int) -> None:
    """Opening and closing the app should not leave empty meetings in the list."""
    if not lines(mid) and not questions(mid):
        _run("DELETE FROM meetings WHERE id=?", (mid,))


def close_stale() -> None:
    """After a crash, a meeting can still look live. Close it at startup."""
    _run("UPDATE meetings SET ended=started WHERE ended IS NULL")
    _run("UPDATE questions SET status='open' WHERE status='answering'")


def meetings(limit: int = 20) -> list[dict]:
    return _rows(
        "SELECT m.*, (SELECT COUNT(*) FROM lines WHERE meeting_id=m.id) AS line_count, "
        "(SELECT COUNT(*) FROM questions WHERE meeting_id=m.id) AS question_count "
        "FROM meetings m ORDER BY m.id DESC LIMIT ?", (limit,))


def meeting(mid: int | None = None) -> dict | None:
    """One meeting, or the newest one."""
    if mid is None:
        rows = _rows("SELECT * FROM meetings ORDER BY id DESC LIMIT 1")
    else:
        rows = _rows("SELECT * FROM meetings WHERE id=?", (mid,))
    return rows[0] if rows else None


# ----- transcript
def add_line(mid: int, ts: float, speaker: str, text: str) -> int:
    return _run("INSERT INTO lines(meeting_id, ts, speaker, text) VALUES(?,?,?,?)",
                (mid, ts, speaker, text)).lastrowid


def set_speaker(line_id: int, speaker: str) -> None:
    _run("UPDATE lines SET speaker=? WHERE id=?", (speaker, line_id))


def lines(mid: int, since: float = 0) -> list[dict]:
    return _rows("SELECT * FROM lines WHERE meeting_id=? AND ts>=? ORDER BY ts, id", (mid, since))


def search(text: str, limit: int = 40) -> list[dict]:
    esc = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return _rows(
        "SELECT l.ts, l.speaker, l.text, l.meeting_id, m.title FROM lines l "
        "JOIN meetings m ON m.id=l.meeting_id WHERE l.text LIKE ? ESCAPE '\\' "
        "ORDER BY l.ts DESC LIMIT ?", (f"%{esc}%", limit))


# ----- questions
def add_question(mid: int, ts: float, speaker: str, text: str) -> int:
    return _run("INSERT INTO questions(meeting_id, ts, speaker, text) VALUES(?,?,?,?)",
                (mid, ts, speaker, text)).lastrowid


def questions(mid: int, status: str | None = None) -> list[dict]:
    if status:
        return _rows("SELECT * FROM questions WHERE meeting_id=? AND status=? ORDER BY id", (mid, status))
    return _rows("SELECT * FROM questions WHERE meeting_id=? ORDER BY id", (mid,))


def question(qid: int) -> dict | None:
    rows = _rows("SELECT * FROM questions WHERE id=?", (qid,))
    return rows[0] if rows else None


def set_status(qid: int, status: str) -> None:
    _run("UPDATE questions SET status=? WHERE id=? AND status!='answered'", (status, qid))


def claim(qid: int) -> bool:
    """Take an open question. False if another answerer already has it."""
    return _run("UPDATE questions SET status='answering' WHERE id=? AND status='open'", (qid,)).rowcount == 1


def save_answer(qid: int, answer: str, by: str, replace: bool = True) -> bool:
    guard = "" if replace else " AND status!='answered'"
    return _run(f"UPDATE questions SET answer=?, answered_by=?, status='answered' WHERE id=?{guard}",
                (answer, by, qid)).rowcount == 1


# ----- text output
def clock(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%H:%M:%S")


def transcript_text(mid: int, since: float = 0) -> str:
    return "\n".join(f"[{clock(r['ts'])}] {r['speaker']}: {r['text']}" for r in lines(mid, since))


def export(mid: int) -> str | None:
    """Write a Markdown copy to meetings/. Returns the path, or None if nothing was said."""
    m, ls, qs = meeting(mid), lines(mid), questions(mid)
    if not m or not (ls or qs):
        return None
    out = [f"# {m['title']}", ""]
    if qs:
        out += ["## Questions and answers", ""]
        for q in qs:
            who = f" *({q['answered_by']})*" if q["answered_by"] else ""
            out += [f"**{q['speaker']}, {clock(q['ts'])}: {q['text']}**", "", (q["answer"] or "_No answer_") + who, ""]
    out += ["## Transcript", ""] + [f"- `{clock(r['ts'])}` **{r['speaker']}:** {r['text']}" for r in ls]
    config.NOTES_DIR.mkdir(exist_ok=True)
    name = datetime.fromtimestamp(m["started"]).strftime("%Y-%m-%d_%H-%M") + f"_{mid}.md"
    path = config.NOTES_DIR / name
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return str(path)
