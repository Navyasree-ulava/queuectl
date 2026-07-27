# QueueCTL

QueueCTL is a production-style CLI background job queue system built in Python using SQLite. It is designed to be robust, handle concurrent workers, ensure no jobs are executed twice, and gracefully recover from unexpected crashes.

## Features

- **Atomic Job Claiming**: Multiple concurrent workers can safely claim jobs without race conditions.
- **Background Multiprocessing**: Workers run as independent OS processes.
- **Graceful Shutdown**: Intercepts SIGTERM/SIGINT to finish current jobs before exiting.
- **Crash Recovery**: Periodically scans for stale jobs (e.g. from SIGKILLed workers) and returns them to the queue.
- **Exponential Backoff Retry**: Failed jobs wait `base ^ attempts` seconds before retrying.
- **Dead Letter Queue (DLQ)**: Jobs failing beyond maximum retries are moved to a DLQ for manual inspection and retry.
- **Persistent Storage**: All jobs, worker states, and configurations are stored durably in an SQLite database.

## Architecture

- **CLI Layer (`cli.py`)**: Uses `argparse` to interpret user commands and act as the entrypoint.
- **Storage Layer (`storage.py`, `database.py`)**: Handles SQLite connections and executes transactions (like atomic claims).
- **Execution Layer (`executor.py`)**: Spawns jobs using `subprocess.run` and manages the state machine (completed, failed, dead).
- **Worker Layer (`worker.py`)**: Manages the multiprocessing pool, signal handlers for graceful shutdown, and the continuous polling loop.
- **Recovery Layer (`recovery.py`)**: A periodic task ensuring system consistency by reclaiming abandoned jobs.

## Installation

Ensure you have Python 3.11+ installed.

```bash
# Clone the repository and cd into it
git clone <repo_url>
cd queuectl

# No external dependencies required! Only standard Python libraries are used.
```

## Usage

Use the provided `queuectl.bat` (on Windows) or run `python -m queuectl.cli` directly.

### Enqueue Jobs

```bash
queuectl enqueue '{"id":"job1","command":"echo Hello World"}'
queuectl enqueue '{"id":"job2","command":"dir"}'
```

### Start Workers

Start workers in the foreground (use another terminal for other commands):

```bash
queuectl worker start --count 3
```

### Stop Workers

Gracefully stop running workers from another terminal:

```bash
queuectl worker stop
```

### Check Status

```bash
queuectl status
```

### List Jobs

```bash
queuectl list --state pending
queuectl list --state pending --json
```

### Dead Letter Queue

```bash
queuectl dlq list
queuectl dlq retry job1
```

### Configuration

```bash
queuectl config set max-retries 5
queuectl config set backoff-base 2
```

## Testing locally

1. **Test basic execution**:
   - `queuectl enqueue '{"id":"test1","command":"echo hello"}'`
   - `queuectl worker start --count 1`
   - Job should complete successfully.

2. **Test failure and retry**:
   - `queuectl enqueue '{"id":"test2","command":"invalid_cmd"}'`
   - Monitor the worker terminal. It will attempt, fail, backoff, retry, and eventually reach the DLQ.
   - `queuectl status` -> Should show 1 dead job.

3. **Test high concurrency**:
   - Write a small script to enqueue 100 jobs: `for /l %x in (1, 1, 100) do queuectl enqueue "{\"id\":\"job%x\",\"command\":\"echo %x\"}"`
   - `queuectl worker start --count 3`
   - All jobs will complete exactly once safely.

4. **Test crash recovery**:
   - Enqueue a long job: `queuectl enqueue '{"id":"long1","command":"timeout 60"}'`
   - `queuectl worker start --count 1`
   - Open Task Manager or find the PID and send a SIGKILL (`kill -9` or `taskkill /F /PID`).
   - Start a new worker. The new worker will detect the stale job after ~15-30 seconds and reclaim it.

5. **Test persistence**:
   - Close the terminals, stop all processes.
   - Run `queuectl status` in a new terminal. The jobs will still exist and remain in their exact state.
