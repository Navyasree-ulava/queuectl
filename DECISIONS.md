# Design Decisions

### 1. Which exact code lines prevent two workers claiming the same job? Explain SQLite atomicity.

In `queuectl/storage.py`, inside the `claim_job` function, the following lines prevent race conditions:

```python
cursor.execute("BEGIN IMMEDIATE")

cursor.execute("""
    SELECT * FROM jobs 
    WHERE state = 'pending' AND (run_after IS NULL OR run_after <= ?)
    LIMIT 1
""", (now,))
row = cursor.fetchone()

if row:
    cursor.execute("""
        UPDATE jobs 
        SET state = 'processing', worker_pid = ?, locked_at = ?, updated_at = ?
        WHERE id = ?
    """, (worker_pid, now, now, row['id']))

conn.commit()
```

**Explanation**: 
SQLite atomicity is achieved here using `BEGIN IMMEDIATE`. This command immediately acquires a `RESERVED` lock on the entire database. If multiple concurrent workers try to execute `BEGIN IMMEDIATE` at exactly the same time, SQLite will allow only one to succeed and acquire the lock, while others will wait (subject to the busy timeout) or fail. Because the lock is held exclusively for writes throughout the transaction, the `SELECT` followed by the `UPDATE` acts as a single, indivisible atomic operation. Thus, no two workers can select and update the same pending job simultaneously.

### 2. Explain SIGKILL recovery step-by-step.

**Step-by-step**:
1. **Processing State**: A worker claims a job, updating its state to `processing` and setting `locked_at` to the current UTC timestamp.
2. **Worker Crash**: The worker process receives a `SIGKILL` (e.g. `kill -9` or a hard OOM kill). Because `SIGKILL` cannot be caught or handled, the worker dies instantly without removing its PID from the database or reverting the job state. The job remains "stuck" in `processing`.
3. **Stale Lock Detection**: The surviving workers (or newly started ones) execute a periodic loop (every 15 seconds in our design) calling `recover_stale_jobs()`. This function scans the database for jobs where `state = 'processing'` and `locked_at` is older than a specific threshold (e.g., 30 seconds ago).
4. **Requeue**: When stale jobs are found, the SQL `UPDATE` statement atomically sets their state back to `pending` and clears the `worker_pid` and `locked_at` fields. A worker can now safely claim the job on its next pass.

**Worst-case recovery time**: The worst-case recovery time is just under 45 seconds (30 seconds for the lock to be considered stale, plus up to 15 seconds for the next recovery loop interval to trigger). This safely satisfies the "under 60 seconds" requirement.

### 3. Does dlq retry reset attempts?

**Decision**: Yes, retrying a job from the Dead Letter Queue resets `attempts` to 0.
**Justification**: A job enters the DLQ because it consistently failed its maximum retry allowance (e.g., due to a temporary downstream outage, a bug in the script, or bad data). When an operator manually triggers a `dlq retry`, it implies that the root cause has been addressed (e.g., the downstream service is back up). Resetting the attempts to 0 gives the job a full fresh lifecycle of retries, which is the expected behavior for manual intervention. If we preserved the attempts (e.g. `attempts = 3`), the first subsequent failure would instantly kill the job again without applying backoff logic.

### 4. Explain worker stop design.

To support `queuectl worker stop` from a different terminal, the system relies on a **PID file based design** implemented via a database table.
When a worker starts, it records its OS Process ID (`pid`) in the `workers` table. When `queuectl worker stop` is executed, it reads all PIDs from this table and sends the `SIGTERM` signal to each using `os.kill(pid, signal.SIGTERM)`. The workers have a registered signal handler that intercepts `SIGTERM` and toggles a `stop_event` flag, allowing them to finish their current job before gracefully exiting.

**Alternatives rejected**:
- **Threads**: Python threads share the same process memory and GIL. You cannot reliably issue a command from a completely separate terminal to stop threads without using sockets or files. Furthermore, threads don't satisfy the strict "OS processes" requirement.
- **Shared Memory**: While `multiprocessing.shared_memory` exists, it is overly complex for merely signaling a shutdown, and requires robust lock management just to read a boolean flag.
- **Sockets**: Binding local TCP/Unix sockets to each worker to listen for a "stop" payload is extremely heavy, prone to port conflicts, and overkill for a simple signal. Signals (`SIGTERM`) are the industry standard for CLI background daemon control.

### 5. Explain how priorities can be added later.

To add a priority queue feature:

**What remains unchanged**:
- The architecture (multiprocessing, atomic claiming).
- The `executor.py` logic and `subprocess` spawning.
- Configuration, DLQ logic, and Crash Recovery mechanisms.

**What needs modification**:
- **Database Schema**: We would add a `priority INTEGER DEFAULT 0` column to the `jobs` table (where a higher number might mean higher priority).
- **Enqueue Logic**: The CLI and `storage.py` enqueue function must be updated to accept and insert an optional priority value.
- **Claim Logic**: The `claim_job` SQL query must be modified to sort the eligible pending jobs by priority before limiting. The query would change from:
  ```sql
  SELECT * FROM jobs WHERE state = 'pending' ... LIMIT 1
  ```
  to:
  ```sql
  SELECT * FROM jobs WHERE state = 'pending' ... ORDER BY priority DESC, created_at ASC LIMIT 1
  ```
