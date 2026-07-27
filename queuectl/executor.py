import subprocess
from datetime import datetime, timedelta, timezone
from typing import Dict, Any
from queuectl.storage import update_job
from queuectl.config import get_backoff_base

def execute_job(job: Dict[str, Any]):
    # job is a dict with id, command, attempts, max_retries
    job_id = job['id']
    command = job['command']
    attempts = job['attempts'] + 1
    max_retries = job['max_retries']
    
    print(f"[{job_id}] Executing: {command} (Attempt {attempts}/{max_retries})")
    
    try:
        # Run command
        result = subprocess.run(
            command, 
            shell=True, 
            capture_output=True, 
            text=True
        )
        
        if result.returncode == 0:
            print(f"[{job_id}] Completed successfully.")
            update_job(job_id, state='completed', attempts=attempts)
        else:
            print(f"[{job_id}] Failed with exit code {result.returncode}. Error: {result.stderr.strip()}")
            handle_failure(job, attempts)
            
    except Exception as e:
        print(f"[{job_id}] Exception during execution: {e}")
        handle_failure(job, attempts)

def handle_failure(job: Dict[str, Any], attempts: int):
    job_id = job['id']
    max_retries = job['max_retries']
    
    if attempts >= max_retries:
        print(f"[{job_id}] Max retries reached. Moving to dead letter queue.")
        update_job(job_id, state='dead', attempts=attempts)
    else:
        backoff_base = get_backoff_base()
        delay_seconds = backoff_base ** attempts
        
        now = datetime.now(timezone.utc)
        run_after = (now + timedelta(seconds=delay_seconds)).isoformat()
        
        print(f"[{job_id}] Will retry in {delay_seconds} seconds.")
        update_job(job_id, state='pending', attempts=attempts, run_after=run_after)
