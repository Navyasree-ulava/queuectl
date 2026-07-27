from dataclasses import dataclass
from typing import Optional

@dataclass
class Job:
    id: str
    command: str
    state: str
    attempts: int
    max_retries: int
    created_at: str
    updated_at: str
    worker_pid: Optional[int] = None
    locked_at: Optional[str] = None
