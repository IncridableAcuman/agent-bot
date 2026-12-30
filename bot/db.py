import sqlite3
from datetime import datetime

from .config import DB_PATH, TZ

DB_PATH.parent.mkdir(parents=True, exist_ok=True)
conn = sqlite3.connect(DB_PATH, check_same_thread=False)
conn.row_factory = sqlite3.Row


def init() -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY, name TEXT, username TEXT,
            first_seen TEXT, blocked INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, name TEXT,
            phone TEXT, details TEXT, status TEXT DEFAULT 'yangi', created TEXT
        );
        CREATE TABLE IF NOT EXISTS relay (
            admin_chat INTEGER, admin_msg INTEGER, user_id INTEGER,
            PRIMARY KEY (admin_chat, admin_msg)
        );
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id TEXT, from_chat INTEGER,
            message_id INTEGER, run_at TEXT, repeat TEXT DEFAULT 'none',
            active INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS warns (
            chat_id INTEGER, user_id INTEGER, count INTEGER DEFAULT 0,
            PRIMARY KEY (chat_id, user_id)
        );
        """
    )
    conn.commit()


def now() -> datetime:
    return datetime.now(TZ)


# ---- users ----
def upsert_user(uid: int, name: str, username: str | None) -> None:
    conn.execute(
        "INSERT INTO users (id, name, username, first_seen) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET name=excluded.name, username=excluded.username, blocked=0",
        (uid, name, username, now().isoformat()),
    )
    conn.commit()


def all_user_ids() -> list[int]:
    return [r["id"] for r in conn.execute("SELECT id FROM users WHERE blocked=0")]


def mark_blocked(uid: int) -> None:
    conn.execute("UPDATE users SET blocked=1 WHERE id=?", (uid,))
    conn.commit()


def stats() -> dict:
    q = lambda sql: conn.execute(sql).fetchone()[0]
    return {
        "users": q("SELECT COUNT(*) FROM users"),
        "active": q("SELECT COUNT(*) FROM users WHERE blocked=0"),
        "orders": q("SELECT COUNT(*) FROM orders"),
        "new_orders": q("SELECT COUNT(*) FROM orders WHERE status='yangi'"),
        "posts": q("SELECT COUNT(*) FROM posts WHERE active=1"),
    }


# ---- orders ----
def add_order(uid: int, name: str, phone: str, details: str) -> int:
    cur = conn.execute(
        "INSERT INTO orders (user_id, name, phone, details, created) VALUES (?, ?, ?, ?, ?)",
        (uid, name, phone, details, now().strftime("%Y-%m-%d %H:%M")),
    )
    conn.commit()
    return cur.lastrowid


def get_order(oid: int):
    return conn.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()


def set_order_status(oid: int, status: str) -> None:
    conn.execute("UPDATE orders SET status=? WHERE id=?", (status, oid))
    conn.commit()


def recent_orders(limit: int = 10, only_new: bool = False):
    where = "WHERE status='yangi'" if only_new else ""
    return conn.execute(f"SELECT * FROM orders {where} ORDER BY id DESC LIMIT ?", (limit,)).fetchall()


def all_orders():
    return conn.execute("SELECT * FROM orders ORDER BY id").fetchall()


# ---- relay (admin reply -> user) ----
def add_relay(admin_chat: int, admin_msg: int, uid: int) -> None:
    conn.execute("INSERT OR REPLACE INTO relay VALUES (?, ?, ?)", (admin_chat, admin_msg, uid))
    conn.commit()


def relay_user(admin_chat: int, admin_msg: int) -> int | None:
    r = conn.execute(
        "SELECT user_id FROM relay WHERE admin_chat=? AND admin_msg=?", (admin_chat, admin_msg)
    ).fetchone()
    return r["user_id"] if r else None


# ---- scheduled posts ----
def add_post(chat_id: str, from_chat: int, message_id: int, run_at: datetime, repeat: str) -> int:
    cur = conn.execute(
        "INSERT INTO posts (chat_id, from_chat, message_id, run_at, repeat) VALUES (?, ?, ?, ?, ?)",
        (chat_id, from_chat, message_id, run_at.isoformat(), repeat),
    )
    conn.commit()
    return cur.lastrowid


def active_posts():
    return conn.execute("SELECT * FROM posts WHERE active=1 ORDER BY run_at").fetchall()


def due_posts():
    return [p for p in active_posts() if datetime.fromisoformat(p["run_at"]) <= now()]


def update_post_time(pid: int, run_at: datetime) -> None:
    conn.execute("UPDATE posts SET run_at=? WHERE id=?", (run_at.isoformat(), pid))
    conn.commit()


def deactivate_post(pid: int) -> bool:
    cur = conn.execute("UPDATE posts SET active=0 WHERE id=? AND active=1", (pid,))
    conn.commit()
    return cur.rowcount > 0


# ---- moderation warns ----
def add_warn(chat_id: int, uid: int) -> int:
    conn.execute(
        "INSERT INTO warns VALUES (?, ?, 1) ON CONFLICT(chat_id, user_id) DO UPDATE SET count=count+1",
        (chat_id, uid),
    )
    conn.commit()
    return conn.execute("SELECT count FROM warns WHERE chat_id=? AND user_id=?", (chat_id, uid)).fetchone()[0]


def reset_warns(chat_id: int, uid: int) -> None:
    conn.execute("DELETE FROM warns WHERE chat_id=? AND user_id=?", (chat_id, uid))
    conn.commit()
