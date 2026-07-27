import sqlite3
import os
from pathlib import Path

# The project root directory (where data/ will be created)
PROJECT_ROOT = Path(__file__).parent.parent.absolute()
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "queue.db"

def get_connection() -> sqlite3.Connection:
    if not DATA_DIR.exists():
        DATA_DIR.mkdir(parents=True, exist_ok=True)
    
    # isolation_level=None enables autocommit mode, but we'll use transactions explicitly where needed
    # Better to keep default behavior or use explicit begin
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    try:
        cursor = conn.cursor()
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                command TEXT,
                state TEXT,
                attempts INTEGER,
                max_retries INTEGER,
                created_at TEXT,
                updated_at TEXT,
                worker_pid INTEGER,
                locked_at TEXT,
                run_after TEXT
            )
        """)
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS config (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS workers (
                pid INTEGER PRIMARY KEY,
                started_at TEXT
            )
        """)
        
        conn.commit()
    finally:
        conn.close()
