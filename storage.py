"""ذخیره‌سازی SQLite با رمزگذاری توکن‌های بازوها."""
import sqlite3
import json
from cryptography.fernet import Fernet, InvalidToken
from config import DATA_DIR

DB_PATH = DATA_DIR / "manager.sqlite3"
KEY_PATH = DATA_DIR / "vault.key"


def _cipher():
    if not KEY_PATH.exists():
        KEY_PATH.write_bytes(Fernet.generate_key())
        try:
            KEY_PATH.chmod(0o600)
        except OSError:
            pass
    return Fernet(KEY_PATH.read_bytes())


def connect():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with connect() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS managed_bots (
            bot_id INTEGER PRIMARY KEY, name TEXT NOT NULL, username TEXT,
            token_encrypted BLOB NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS user_states (
            user_id INTEGER PRIMARY KEY, state TEXT NOT NULL, payload TEXT NOT NULL DEFAULT '{}'
        )""")


def save_state(user_id, state, payload):
    with connect() as con:
        con.execute(
            "INSERT INTO user_states(user_id,state,payload) VALUES(?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET state=excluded.state,payload=excluded.payload",
            (user_id, state, json.dumps(payload, ensure_ascii=False)),
        )


def get_state(user_id):
    with connect() as con:
        row = con.execute("SELECT state,payload FROM user_states WHERE user_id=?", (user_id,)).fetchone()
    if not row:
        return None, {}
    try:
        return row["state"], json.loads(row["payload"])
    except (ValueError, TypeError):
        return None, {}


def clear_state(user_id):
    with connect() as con:
        con.execute("DELETE FROM user_states WHERE user_id=?", (user_id,))


def add_bot(bot_id, name, username, token):
    encrypted = _cipher().encrypt(token.encode("utf-8"))
    with connect() as con:
        con.execute(
            "INSERT INTO managed_bots(bot_id,name,username,token_encrypted) VALUES(?,?,?,?) "
            "ON CONFLICT(bot_id) DO UPDATE SET name=excluded.name,username=excluded.username,token_encrypted=excluded.token_encrypted",
            (int(bot_id), name, username, encrypted),
        )


def list_bots():
    with connect() as con:
        rows = con.execute(
            "SELECT bot_id,name,username,created_at FROM managed_bots ORDER BY created_at DESC"
        ).fetchall()
    return [dict(row) for row in rows]


def get_bot(bot_id):
    with connect() as con:
        row = con.execute("SELECT * FROM managed_bots WHERE bot_id=?", (int(bot_id),)).fetchone()
    if not row:
        return None
    try:
        token = _cipher().decrypt(bytes(row["token_encrypted"])).decode("utf-8")
    except (InvalidToken, ValueError):
        raise RuntimeError("کلید رمزگذاری توکن‌ها معتبر نیست؛ فایل data/vault.key را حذف نکنید.")
    result = dict(row)
    result["token"] = token
    return result


def delete_bot(bot_id):
    with connect() as con:
        con.execute("DELETE FROM managed_bots WHERE bot_id=?", (int(bot_id),))

def update_bot_name(bot_id, name):
    with connect() as con:
        con.execute("UPDATE managed_bots SET name=? WHERE bot_id=?", (name, int(bot_id)))

