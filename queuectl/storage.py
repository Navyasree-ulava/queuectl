import sqlite3
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from queuectl.database import get_connection
from queuectl.config import get_max_retries

def get_now() -> str:
    return datetime.now(timezone.utc).isoformat()

def enqueue_job(job_id: str, command: str) -> bool:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        now = get_now()
        max_retries = get_max_retries()
        
        try:
            cursor.execute("""
                INSERT INTO jobs (id, command, state, attempts, max_retries, created_at, updated_at)
                VALUES (?, ?, 'pending', 0, ?, ?, ?)
            """, (job_id, command, max_retries, now, now))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False # Job already exists
    finally:
        conn.close()

def get_status() -> Dict[str, int]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        
        # Count states
        cursor.execute("SELECT state, COUNT(*) as cnt FROM jobs GROUP BY state")
        counts = {row['state']: row['cnt'] for row in cursor.fetchall()}
        
        # Count active workers
        cursor.execute("SELECT COUNT(*) as cnt FROM workers")
        active_workers = cursor.fetchone()['cnt']
        
        return {
            "pending": counts.get("pending", 0),
            "processing": counts.get("processing", 0),
            "completed": counts.get("completed", 0),
            "failed": counts.get("failed", 0),
            "dead": counts.get("dead", 0),
            "workers": active_workers
        }
    finally:
        conn.close()

def list_jobs(state: str) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM jobs WHERE state = ?", (state,))
        return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()

def retry_dlq_job(job_id: str) -> bool:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        # Ensure the job is actually dead before retrying
        cursor.execute("SELECT state FROM jobs WHERE id = ?", (job_id,))
        row = cursor.fetchone()
        if not row or row['state'] != 'dead':
            return False
            
        now = get_now()
        # Note: We reset attempts to 0 here to give it a fresh start, as per DECISIONS.md choice.
        cursor.execute("""
            UPDATE jobs 
            SET state = 'pending', attempts = 0, updated_at = ?, run_after = NULL 
            WHERE id = ? AND state = 'dead'
        """, (now, job_id))
        
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()

def claim_job(worker_pid: int) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        now = get_now()
        
        cursor.execute("BEGIN IMMEDIATE")
        
        # Find a pending job that is ready to run
        cursor.execute("""
            SELECT * FROM jobs 
            WHERE state = 'pending' 
              AND (run_after IS NULL OR run_after <= ?)
            LIMIT 1
        """, (now,))
        row = cursor.fetchone()
        
        if not row:
            conn.commit()
            return None
            
        job_id = row['id']
        cursor.execute("""
            UPDATE jobs 
            SET state = 'processing', worker_pid = ?, locked_at = ?, updated_at = ?
            WHERE id = ?
        """, (worker_pid, now, now, job_id))
        
        conn.commit()
        
        # Return updated job
        cursor.execute("SELECT * FROM jobs WHERE id = ?", (job_id,))
        return dict(cursor.fetchone())
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def update_job(job_id: str, state: str, attempts: int, run_after: Optional[str] = None):
    conn = get_connection()
    try:
        cursor = conn.cursor()
        now = get_now()
        cursor.execute("""
            UPDATE jobs 
            SET state = ?, attempts = ?, updated_at = ?, run_after = ?, worker_pid = NULL, locked_at = NULL
            WHERE id = ?
        """, (state, attempts, now, run_after, job_id))
        conn.commit()
    finally:
        conn.close()
