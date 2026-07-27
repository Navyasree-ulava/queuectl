import time
from datetime import datetime, timedelta, timezone
from queuectl.database import get_connection

def recover_stale_jobs():
    """
    Finds jobs that have been in 'processing' state for more than 30 seconds
    and resets them to 'pending'. This handles worker crashes (SIGKILL).
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        
        now = datetime.now(timezone.utc)
        threshold = (now - timedelta(seconds=30)).isoformat()
        
        cursor.execute("""
            UPDATE jobs 
            SET state = 'pending', worker_pid = NULL, locked_at = NULL, updated_at = ?
            WHERE state = 'processing' AND locked_at < ?
        """, (now.isoformat(), threshold))
        
        recovered_count = cursor.rowcount
        conn.commit()
        
        if recovered_count > 0:
            print(f"Recovered {recovered_count} stale job(s) from crashed workers.")
            
    except Exception as e:
        print(f"Error during crash recovery: {e}")
    finally:
        conn.close()
