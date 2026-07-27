import os
import sys
import time
import signal
import multiprocessing
from datetime import datetime, timezone
from queuectl.database import get_connection
from queuectl.storage import claim_job
from queuectl.executor import execute_job
from queuectl.recovery import recover_stale_jobs

def sig_handler(signum, frame):
    # This handler will only be effective on Unix-like systems for SIGTERM.
    # On Windows, os.kill(pid, SIGTERM) is equivalent to TerminateProcess (kill -9).
    pass

class WorkerProcess(multiprocessing.Process):
    def __init__(self):
        super().__init__()
        self.stop_event = multiprocessing.Event()

    def run(self):
        # Setup signal handlers for graceful shutdown
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
        
        pid = os.getpid()
        self._register_worker(pid)
        print(f"Worker {pid} started.")
        
        last_recovery = 0
        
        try:
            while not self.stop_event.is_set():
                # Periodically recover stale jobs (e.g. every 15 seconds)
                current_time = time.time()
                if current_time - last_recovery > 15:
                    recover_stale_jobs()
                    last_recovery = current_time
                    
                job = claim_job(pid)
                if job:
                    execute_job(job)
                else:
                    # Sleep briefly to prevent high CPU usage
                    time.sleep(1)
        finally:
            self._unregister_worker(pid)
            print(f"Worker {pid} stopped.")

    def _signal_handler(self, signum, frame):
        print(f"Worker {os.getpid()} received signal {signum}. Initiating graceful shutdown...")
        self.stop_event.set()

    def _register_worker(self, pid: int):
        conn = get_connection()
        try:
            cursor = conn.cursor()
            now = datetime.now(timezone.utc).isoformat()
            cursor.execute(
                "INSERT INTO workers (pid, started_at) VALUES (?, ?)",
                (pid, now)
            )
            conn.commit()
        finally:
            conn.close()

    def _unregister_worker(self, pid: int):
        conn = get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM workers WHERE pid = ?", (pid,))
            conn.commit()
        finally:
            conn.close()

def start_workers(count: int):
    workers = []
    for _ in range(count):
        w = WorkerProcess()
        w.start()
        workers.append(w)
        
    # Wait for all workers to finish (e.g. if Ctrl+C is pressed in this terminal)
    try:
        for w in workers:
            w.join()
    except KeyboardInterrupt:
        print("Main process received Ctrl+C. Waiting for workers to shut down gracefully...")
        for w in workers:
            w.join()

def stop_workers():
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT pid FROM workers")
        rows = cursor.fetchall()
        
        if not rows:
            print("No active workers found.")
            return
            
        for row in rows:
            pid = row['pid']
            print(f"Sending SIGTERM to worker {pid}")
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError as e:
                print(f"Failed to kill worker {pid}: {e}")
                
            # Optimistically remove from DB, though worker should do it if graceful
            cursor.execute("DELETE FROM workers WHERE pid = ?", (pid,))
            
        conn.commit()
        print("Stop signals sent.")
    finally:
        conn.close()
