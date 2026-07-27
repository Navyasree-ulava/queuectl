from queuectl.database import get_connection

def set_config(key: str, value: str):
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO config (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=?",
            (key, value, value)
        )
        conn.commit()
    finally:
        conn.close()

def get_config(key: str, default: str) -> str:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM config WHERE key = ?", (key,))
        row = cursor.fetchone()
        return row["value"] if row else default
    finally:
        conn.close()

def get_max_retries() -> int:
    return int(get_config("max-retries", "3"))

def get_backoff_base() -> int:
    return int(get_config("backoff-base", "2"))
