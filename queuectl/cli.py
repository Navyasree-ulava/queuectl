import argparse
import json
import sys
from queuectl.database import init_db
from queuectl.config import set_config
import queuectl.storage as storage

def main():
    init_db()
    parser = argparse.ArgumentParser(prog="queuectl", description="QueueCTL - Background job queue system")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Enqueue
    enqueue_parser = subparsers.add_parser("enqueue", help="Enqueue a new job")
    enqueue_parser.add_argument("payload", help="JSON payload containing id and command")

    # Worker
    worker_parser = subparsers.add_parser("worker", help="Worker management")
    worker_sub = worker_parser.add_subparsers(dest="worker_command", required=True)
    
    start_parser = worker_sub.add_parser("start", help="Start workers")
    start_parser.add_argument("--count", type=int, default=1, help="Number of workers to start")
    
    stop_parser = worker_sub.add_parser("stop", help="Stop workers")

    # Status
    subparsers.add_parser("status", help="Show queue status")

    # List
    list_parser = subparsers.add_parser("list", help="List jobs")
    list_parser.add_argument("--state", required=True, help="Job state (e.g., pending)")
    list_parser.add_argument("--json", action="store_true", help="Output only JSON array")

    # DLQ
    dlq_parser = subparsers.add_parser("dlq", help="Dead Letter Queue management")
    dlq_sub = dlq_parser.add_subparsers(dest="dlq_command", required=True)
    
    dlq_sub.add_parser("list", help="List dead jobs")
    retry_parser = dlq_sub.add_parser("retry", help="Retry a dead job")
    retry_parser.add_argument("id", help="Job ID to retry")

    # Config
    config_parser = subparsers.add_parser("config", help="Configuration management")
    config_sub = config_parser.add_subparsers(dest="config_command", required=True)
    
    set_parser = config_sub.add_parser("set", help="Set configuration value")
    set_parser.add_argument("key", help="Configuration key")
    set_parser.add_argument("value", help="Configuration value")

    args = parser.parse_args()

    if args.command == "enqueue":
        handle_enqueue(args.payload)
    elif args.command == "worker":
        if args.worker_command == "start":
            handle_worker_start(args.count)
        elif args.worker_command == "stop":
            handle_worker_stop()
    elif args.command == "status":
        handle_status()
    elif args.command == "list":
        handle_list(args.state, args.json)
    elif args.command == "dlq":
        if args.dlq_command == "list":
            handle_dlq_list()
        elif args.dlq_command == "retry":
            handle_dlq_retry(args.id)
    elif args.command == "config":
        if args.config_command == "set":
            handle_config_set(args.key, args.value)

def handle_enqueue(payload: str):
    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        print("Error: Invalid JSON payload")
        sys.exit(1)
        
    if "id" not in data or "command" not in data:
        print("Error: Payload must contain 'id' and 'command'")
        sys.exit(1)
        
    success = storage.enqueue_job(data["id"], data["command"])
    if success:
        print(f"Enqueued job {data['id']}")
    else:
        print(f"Error: Job {data['id']} already exists")
        sys.exit(1)

def handle_worker_start(count: int):
    print(f"Starting {count} workers (Not fully implemented yet)")
    # TODO: call worker.py

def handle_worker_stop():
    print("Stopping workers (Not fully implemented yet)")
    # TODO: call worker.py

def handle_status():
    status = storage.get_status()
    print("Queue Status:")
    print(f"  Pending:    {status['pending']}")
    print(f"  Processing: {status['processing']}")
    print(f"  Completed:  {status['completed']}")
    print(f"  Failed:     {status['failed']}")
    print(f"  Dead:       {status['dead']}")
    print(f"  Active Workers: {status['workers']}")

def handle_list(state: str, json_format: bool):
    jobs = storage.list_jobs(state)
    if json_format:
        print(json.dumps(jobs))
    else:
        if not jobs:
            print(f"No jobs in '{state}' state.")
            return
        for job in jobs:
            print(f"[{job['id']}] cmd: '{job['command']}' | attempts: {job['attempts']}/{job['max_retries']} | updated: {job['updated_at']}")

def handle_dlq_list():
    handle_list("dead", False)

def handle_dlq_retry(job_id: str):
    success = storage.retry_dlq_job(job_id)
    if success:
        print(f"Successfully moved job '{job_id}' from dead to pending.")
    else:
        print(f"Error: Job '{job_id}' not found or not in 'dead' state.")
        sys.exit(1)

def handle_config_set(key: str, value: str):
    set_config(key, value)
    print(f"Config '{key}' set to '{value}'")

if __name__ == "__main__":
    main()
