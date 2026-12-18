"""项目基本信息的 SQLite 存储；数据库路径始终相对于本文件。"""
import sqlite3
import os
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from uuid import uuid4

DB_PATH = Path(os.environ.get("ORAL_HISTORY_DB", Path(__file__).resolve().parent / "data" / "projects.sqlite3")).expanduser().resolve()
DEMO_ID = "demo-fictional-001"
_guest = ContextVar("guest_database", default=None)


class GuestDatabase:
    """Keep an isolated in-memory database alive across reruns of one tab."""
    def __init__(self, course=False):
        self.course = course
        self.calls = 0
        self.uri = f"file:{uuid4().hex}?mode=memory&cache=shared"
        self._keeper = sqlite3.connect(self.uri, uri=True, check_same_thread=False)

    def close(self):
        self._keeper.close()


@contextmanager
def guest_session(database):
    token = _guest.set(database)
    try:
        yield
    finally:
        _guest.reset(token)


def is_guest():
    return _guest.get() is not None


def course_session():
    db = _guest.get()
    return db if db and db.course else None


@contextmanager
def connect():
    guest = _guest.get()
    if guest is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(DB_PATH)
    else:
        conn = sqlite3.connect(guest.uri, uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def initialize():
    with connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, name TEXT NOT NULL, question TEXT NOT NULL)")
        conn.execute("INSERT OR IGNORE INTO projects VALUES (?, ?, ?)", (
            DEMO_ID, "老街书摊的回忆（虚构示例）", "虚构的老街书摊何时开始营业？不同来源能支持哪些说法？"))
        from workflow import initialize_schema
        initialize_schema(conn)


def create_project(name, question):
    name, question = name.strip(), question.strip()
    if not name or not question:
        raise ValueError("请填写项目名称和调查问题，不能只输入空格。")
    project_id = str(uuid4())
    with connect() as conn:
        conn.execute("INSERT INTO projects VALUES (?, ?, ?)", (project_id, name, question))
    return project_id


def list_projects():
    with connect() as conn:
        return [dict(row) for row in conn.execute("SELECT id, name, question FROM projects ORDER BY rowid DESC")]
